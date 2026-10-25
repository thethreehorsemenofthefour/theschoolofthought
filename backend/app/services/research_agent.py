"""Deep research agent behind the landing page.

1. grill(): a few sharp questions about the user's prompt before any research.
2. ResearchRun: plans search queries, searches the web (DuckDuckGo Lite, Wikipedia),
   reads the best pages, extracts facts with exact quotes and keeps only the facts
   whose quote really appears in the page.
3. It then writes the brief the rest of the pipeline reads: the decision and options,
   sourced background and numbers, the roles (stakeholders who become agents), the
   assumptions to test and the event that starts the simulation.

The model returns structured fields; the markdown is rendered here, so every number in
"Key numbers" traces back to a verified quote from a numbered source.
"""

from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from ..utils import llm_usage, model_profiles, responses_client
from ..utils.logger import get_logger

logger = get_logger("gitofthought.research")

UA = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/126.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
}
SEARCH_URL = "https://lite.duckduckgo.com/lite/"
WIKI_URL = "https://en.wikipedia.org/w/api.php"
READER_URL = "https://r.jina.ai/"
SKIP_DOMAINS = ("youtube.com", "youtu.be", "reddit.com", "x.com", "twitter.com", "facebook.com", "instagram.com",
                "tiktok.com", "pinterest.com", "linkedin.com", "quora.com")
MAX_QUERIES = 25
MAX_SOURCES = 20
PAGE_CHARS = 14000
EXTRACT_CHARS = 9000


# ───────────────────────────────────────────────────────────── grill

GRILL_SYSTEM = """You are a sharp strategy advisor. Before researching a decision you grill the decision-maker
so the research answers the right question. Ask about what is specific to THEIR prompt; never generic filler.

Cover, in 4 to 6 questions:
- who decides and what the real options are (including doing nothing or waiting)
- timing or horizon
- how success is measured, and hard constraints (budget, risk appetite, regulation)
- the uncertainty they worry about most
- numbers they already know that research cannot find (volumes, budgets, targets)

Return JSON only:
{"restated": "one sentence restating the decision as you understand it",
 "questions": [{"id": "q1", "question": "...", "why": "one short line on why it changes the research",
                "options": ["up to 4 likely answers, or an empty list"], "placeholder": "an example answer"}]}"""


def today() -> str:
    return time.strftime("%d %B %Y")


def grill(prompt: str, llm) -> dict:
    raw = llm.chat_json(messages=[{"role": "system", "content": GRILL_SYSTEM},
                                  {"role": "user", "content": f"Today is {today()}.\nDecision prompt:\n{prompt}"}],
                        temperature=0.4, max_tokens=1500)
    questions = []
    for i, q in enumerate((raw or {}).get("questions") or []):
        if not isinstance(q, dict) or not str(q.get("question") or "").strip():
            continue
        options = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()][:4]
        questions.append({"id": f"q{i + 1}", "question": str(q["question"]).strip(),
                          "why": str(q.get("why") or "").strip(), "options": options,
                          "placeholder": str(q.get("placeholder") or "").strip()})
    if not questions:
        raise ValueError("The model returned no questions")
    return {"restated": str((raw or {}).get("restated") or prompt).strip(), "questions": questions[:6]}


# ───────────────────────────────────────────────────────────── web

def _domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


_DDG = {"blocked_until": 0.0}
_DDG_LOCK = threading.Lock()
DDG_PAUSE = 600  # seconds to leave DuckDuckGo alone after it answers with a bot check


def _skip(url: str) -> bool:
    return not url.startswith("http") or any(_domain(url).endswith(d) for d in SKIP_DOMAINS)


def ddg_blocked() -> bool:
    return time.time() < _DDG["blocked_until"]


def ddg_search(query: str, client: httpx.Client, limit: int = 6) -> list[dict]:
    """DuckDuckGo Lite results. A bot check pauses DuckDuckGo for a while instead of retrying."""
    if ddg_blocked():
        return []
    with _DDG_LOCK:  # one request at a time, spaced out
        if ddg_blocked():
            return []
        try:
            r = client.post(SEARCH_URL, data={"q": query})
        except httpx.HTTPError as exc:
            logger.warning(f"Search failed for {query!r}: {exc}")
            return []
        finally:
            time.sleep(0.6)
    if r.status_code == 202 or "anomaly" in r.text[:30000].lower():
        _DDG["blocked_until"] = time.time() + DDG_PAUSE
        logger.warning(f"DuckDuckGo answered with a bot check; not using it for {DDG_PAUSE // 60} minutes")
        return []
    soup = BeautifulSoup(r.text, "lxml")
    snippets = [td.get_text(" ", strip=True) for td in soup.select("td.result-snippet")]
    results = []
    for i, a in enumerate(soup.select("a.result-link")):
        url = a.get("href") or ""
        if _skip(url):
            continue
        results.append({"title": a.get_text(" ", strip=True), "url": url,
                        "snippet": snippets[i] if i < len(snippets) else ""})
        if len(results) >= limit:
            break
    return results


def wiki_search(query: str, client: httpx.Client, limit: int = 3) -> list[dict]:
    try:
        r = client.get(WIKI_URL, params={"action": "query", "list": "search", "srsearch": query,
                                         "format": "json", "srlimit": limit})
        return [{"title": item["title"], "url": f"https://en.wikipedia.org/wiki/{item['title'].replace(' ', '_')}",
                 "snippet": re.sub(r"<[^>]+>", "", item.get("snippet", ""))}
                for item in r.json().get("query", {}).get("search", [])]
    except (httpx.HTTPError, ValueError, KeyError):
        return []


def search_web(query: str, client: httpx.Client, limit: int = 6) -> list[dict]:
    """DuckDuckGo Lite results: title, url, snippet. Falls back to Wikipedia search."""
    return ddg_search(query, client, limit) or wiki_search(query, client)


def find_pages(query: str, client: httpx.Client, prefer_hosted: bool) -> tuple[list[dict], str]:
    """Pages for one query and the engine that found them.

    The better profile asks the hosted web search first; the NVIDIA profile asks DuckDuckGo
    first and uses the hosted search only when DuckDuckGo is unavailable. Wikipedia is last.
    """
    order = ("hosted", "duckduckgo") if prefer_hosted else ("duckduckgo", "hosted")
    for engine in order:
        if engine == "hosted":
            if not responses_client.configured():
                continue
            try:
                hits = [h for h in hosted_web_search(query) if not _skip(h["url"])]
            except Exception as exc:  # the endpoint being down must not stop the research
                logger.warning(f"Hosted search failed for {query!r}: {exc}")
                continue
        else:
            hits = ddg_search(query, client)
        if hits:
            return hits, engine
    return wiki_search(query, client), "wikipedia"


def hosted_web_search(query: str) -> list[dict]:
    """Pages found by the better model's hosted web search; its token use is logged."""
    res = responses_client.web_search(query)
    usage = res.get("usage") or {}
    llm_usage.record("better", f"better:{responses_client.default_model()}@low", "research_search",
                     {"usage": {"prompt_tokens": usage.get("input_tokens", 0),
                                "completion_tokens": usage.get("output_tokens", 0),
                                "completion_tokens_details": usage.get("output_tokens_details") or {}}})
    return res.get("pages") or []


def _page_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form", "svg", "iframe"]):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    lines = []
    for el in root.find_all(["h1", "h2", "h3", "p", "li", "td", "blockquote"]):
        text = re.sub(r"\s+", " ", el.get_text(" ", strip=True))
        if len(text) >= 40 or el.name in ("h1", "h2", "h3"):
            lines.append(text)
    return "\n".join(dict.fromkeys(lines))


def fetch_page(url: str, client: httpx.Client) -> str:
    """Readable text of a page; pages that need JavaScript go through a reader service."""
    text = ""
    try:
        r = client.get(url, timeout=15)
        if r.status_code == 200 and "html" in r.headers.get("content-type", ""):
            text = _page_text(r.text)
    except httpx.HTTPError:
        pass
    if len(text) < 800:
        try:
            r = client.get(READER_URL + url, timeout=25, headers={**UA, "Accept": "text/plain"})
            if r.status_code == 200 and len(r.text) > len(text):
                text = r.text
        except httpx.HTTPError:
            pass
    return text[:PAGE_CHARS]


# ───────────────────────────────────────────────────────────── facts

def _norm(text: str) -> str:
    text = (text or "").lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip(" .\"'")


def quote_in(quote: str, text: str) -> bool:
    q = _norm(quote)
    return len(q) >= 20 and q in _norm(text)


EXTRACT_SYSTEM = """You extract facts from one web page for a decision brief. Copy each quote EXACTLY as it
appears in the page (one sentence or clause, at least 8 words). Prefer numbers (volumes, shares, prices, dates,
costs), named players and what they did, regulation, and risks. Skip anything unrelated to the decision.
Return JSON only: {"facts": [{"claim": "short paraphrase", "quote": "exact text from the page",
"kind": "number|player|regulation|risk|context"}]} with at most 6 facts, or an empty list."""


def extract_facts(decision: str, title: str, text: str, llm) -> list[dict]:
    raw = llm.chat_json(messages=[
        {"role": "system", "content": EXTRACT_SYSTEM},
        {"role": "user", "content": f"Decision: {decision}\n\nPage: {title}\n\n{text[:EXTRACT_CHARS]}"},
    ], temperature=0.0, max_tokens=1200)
    facts = []
    for f in (raw or {}).get("facts") or []:
        if isinstance(f, dict) and quote_in(str(f.get("quote") or ""), text):
            facts.append({"claim": str(f.get("claim") or "").strip(), "quote": str(f["quote"]).strip(),
                          "kind": str(f.get("kind") or "context").strip()})
    return facts


# ───────────────────────────────────────────────────────────── plan and brief

PLAN_SYSTEM = """You plan the web research for a decision. Return JSON only:
{"title": "short brief title", "decision": "one sentence: who decides what",
 "actor": "the decision-maker", "options": ["2 to 4 real options, including waiting or doing nothing if relevant"],
 "horizon": "time window", "queries": ["as many specific web search queries as the decision needs, at most 25: market size and volumes,
 the main players and recent moves, costs and economics, regulation, risks, comparable launches"]}"""

BRIEF_SYSTEM = """You write the brief that seeds a multi-agent simulation of a decision. Use ONLY the
numbered facts given; cite them by number. Never invent numbers. Return JSON only:
{"title": "...",
 "decision": "2-3 sentences: who decides, what, by when",
 "options": ["..."],
 "background": [{"text": "one sentence", "sources": [1, 4]}],
 "key_numbers": [{"metric": "...", "value": "as written in the fact", "source": 3}],
 "roles": [{"name": "the role as people would recognise it, e.g. 'The desk risk officer' or 'CEX-DEX arbitrageurs'",
            "type": "a 1-3 word entity type, e.g. 'Risk officer', 'Arbitrageur', 'Routing analyst', 'Crypto commentator'",
            "kind": "person|organisation|group",
            "description": "who they are and their stake", "wants": "what they want", "reaction": "how they would likely react"}],
 "assumptions": ["6 to 8 assumptions the outcome depends on, each testable"],
 "event": "the announcement or change that starts the simulation, in 1-2 sentences",
 "requirement": "Simulate how ... react after ... Predict whether <actor> should <options>, and which assumptions the outcome depends on."}

Roles are the agents of a public conversation, so cast the people who would actually talk about this and react
to each other, not a list of institutions. Give 8 to 12 roles:
- 2 or 3 people inside the decision-maker's team with different incentives (e.g. the sponsor, the analyst who
  modelled it, the risk or compliance owner)
- the operators of direct competitors, who will defend their position
- the practitioners whose money or work the decision changes: customers, traders, arbitrageurs, partners,
  intermediaries (always at least one group of customers or traders)
- the infrastructure or platform people the outcome depends on
- one regulator or compliance voice
- an analyst who explains the mechanics, and commentators or critics who shape the narrative
Name a real organisation from the facts only when it is itself a party (e.g. "Jupiter's routing team"). At most
three roles may be institutions with no person behind them. Never invent named private individuals. Each role's
"type" is the kind of participant it is, specific to this market (not "Person" or "Organisation")."""


def _facts_block(sources: list[dict]) -> str:
    lines = []
    for s in sources:
        for f in s["facts"]:
            lines.append(f"[{s['id']}] ({s['domain']}) {f['claim']} | quote: \"{f['quote']}\"")
    return "\n".join(lines)


def render_brief(b: dict, sources: list[dict]) -> str:
    """The brief as markdown, in the format the ontology, persona and audit steps read."""
    ids = {s["id"] for s in sources}
    cite = lambda refs: "".join(f"[S{r}]" for r in refs if r in ids)  # noqa: E731
    out = [f"# Market brief: {b['title']}", "", "## The decision", "", b["decision"], ""]
    if b.get("options"):
        out += ["Options:", ""] + [f"- {o}" for o in b["options"]] + [""]
    if b.get("background"):
        out += ["## Background", ""] + [f"- {x['text']} {cite(x.get('sources') or [])}".rstrip() for x in b["background"]] + [""]
    if b.get("key_numbers"):
        out += ["## Key numbers", "", "| Metric | Value | Source |", "|---|---|---|"]
        out += [f"| {n['metric']} | {n['value']} | [S{n['source']}] |" for n in b["key_numbers"]] + [""]
    if b.get("roles"):
        out += ["## Who is involved", ""]
        for r in b["roles"]:
            line = f"- **{r['name']}** ({r.get('type') or r.get('kind') or 'group'}): {r.get('description', '').rstrip('.')}."
            if r.get("wants"):
                line += f" Wants: {r['wants'].rstrip('.')}."
            if r.get("reaction"):
                line += f" Likely reaction: {r['reaction'].rstrip('.')}."
            out.append(line)
        out.append("")
    if b.get("assumptions"):
        out += ["## Key assumptions to test", ""] + [f"- A{i + 1}: {a}" for i, a in enumerate(b["assumptions"])] + [""]
    if b.get("event"):
        out += ["## The announcement that starts the simulation", "", b["event"], ""]
    out += ["## Sources", ""] + [f"- [S{s['id']}] {s['title']}. {s['domain']}. {s['url']}" for s in sources if s["facts"]]
    return "\n".join(out).strip() + "\n"


ROLE_KEYS = ("roles", "stakeholders", "actors", "agents", "cast")


def _unwrap(raw) -> dict:
    """The brief object, also when the model wrapped it ({"brief": {...}})."""
    if not isinstance(raw, dict):
        return {}
    if not any(k in raw for k in ("decision", *ROLE_KEYS)):
        inner = [v for v in raw.values() if isinstance(v, dict)]
        if len(inner) == 1:
            return inner[0]
    return raw


def _ref(value) -> int | None:
    """A source number written as 3, "3", "S3", "[S3]" or [3]."""
    if isinstance(value, list):
        value = value[0] if value else None
    m = re.search(r"\d+", str(value if value is not None else ""))
    return int(m.group()) if m else None


def _backs(source: dict, digits: list[str]) -> bool:
    """True when one verified quote from the source contains every number in the value."""
    return any(all(d in _norm(f["quote"]) for d in digits) for f in source["facts"])


def clean_brief(raw: dict, sources: list[dict], plan: dict) -> dict:
    """Keep only citations to real sources and numbers that appear in that source's verified quotes."""
    by_id = {s["id"]: s for s in sources}
    as_list = lambda v: v if isinstance(v, list) else []  # noqa: E731
    raw = _unwrap(raw)
    background = []
    for x in as_list(raw.get("background")):
        if isinstance(x, dict) and str(x.get("text") or "").strip():
            refs = [r for r in dict.fromkeys(_ref(r) for r in as_list(x.get("sources"))) if r in by_id]
            background.append({"text": str(x["text"]).strip(), "sources": refs})
    numbers, dropped = [], []
    for n in as_list(raw.get("key_numbers")):
        if not isinstance(n, dict):
            continue
        metric, value = str(n.get("metric") or "").strip(), str(n.get("value") or "").strip()
        digits = [d.rstrip(".,") for d in re.findall(r"\d[\d.,]*", value)]
        src = by_id.get(_ref(n.get("source")))
        if src is None and digits:
            # No usable citation: credit the source whose verified quote holds the number, if one does
            src = next((s for s in sources if _backs(s, digits)), None)
        if src and digits and _backs(src, digits):
            numbers.append({"metric": metric, "value": value, "source": src["id"]})
        else:
            dropped.append({"metric": metric, "value": value})
    role_list = next((as_list(raw.get(k)) for k in ROLE_KEYS if as_list(raw.get(k))), [])
    roles = [r for r in role_list if isinstance(r, dict) and str(r.get("name") or "").strip()]
    assumptions = [str(a).strip() for a in as_list(raw.get("assumptions")) if str(a).strip()][:8]
    return {
        "title": str(raw.get("title") or plan.get("title") or "Decision brief").strip(),
        "decision": str(raw.get("decision") or plan.get("decision") or "").strip(),
        "options": [str(o).strip() for o in as_list(raw.get("options")) or plan.get("options") or [] if str(o).strip()],
        "background": background, "key_numbers": numbers,
        "dropped_numbers": len(dropped), "removed_numbers": dropped,
        "roles": [{k: str(r.get(k) or "").strip() for k in ("name", "type", "kind", "description", "wants", "reaction")}
                  for r in roles][:14],
        "assumptions": assumptions,
        "event": str(raw.get("event") or "").strip(),
        "requirement": str(raw.get("requirement") or "").strip(),
    }


# ───────────────────────────────────────────────────────────── run

class ResearchRun:
    """One research job. report(progress, message, detail) is called as it goes."""

    def __init__(self, prompt: str, answers: list[dict], llm, report: Callable[[int, str, dict], None],
                 summarizer=None):
        self.prompt = prompt.strip()
        self.answers = [a for a in answers or [] if str(a.get("answer") or "").strip()]
        self.llm = llm  # orchestrator: plan and brief
        self.summarizer = summarizer or llm  # per-source fact extraction
        self.report = report
        self.detail = {"phase": "plan", "log": [], "queries": [], "sources": [], "facts": 0}

    def _log(self, progress: int, message: str, phase: Optional[str] = None):
        if phase:
            self.detail["phase"] = phase
        self.detail["log"] = (self.detail["log"] + [{"t": time.strftime("%H:%M:%S"), "text": message}])[-80:]
        self.report(progress, message, self.detail)

    def context(self) -> str:
        qa = "\n".join(f"- {a.get('question', '').strip()} {a['answer'].strip()}" for a in self.answers)
        return (f"Today is {today()}. Use it for any timeline.\n\nPrompt: {self.prompt}"
                + (f"\n\nWhat the decision-maker told us:\n{qa}" if qa else ""))

    def run(self) -> dict:
        self._log(3, "Planning the research", "plan")
        plan = self.llm.chat_json(messages=[{"role": "system", "content": PLAN_SYSTEM},
                                            {"role": "user", "content": self.context()}],
                                  temperature=0.3, max_tokens=1200) or {}
        queries = [str(q).strip() for q in plan.get("queries") or [] if str(q).strip()][:MAX_QUERIES] or [self.prompt]
        self.detail["plan"] = {k: plan.get(k) for k in ("title", "decision", "actor", "options", "horizon")}
        self.detail["queries"] = [{"q": q, "status": "pending", "results": 0} for q in queries]
        self._log(8, f"{len(queries)} searches planned", "search")

        found: dict[str, dict] = {}
        prefer_hosted = model_profiles.active() == "better" and responses_client.configured()
        engines: set[str] = set()
        names = {"hosted": "hosted web search", "duckduckgo": "DuckDuckGo", "wikipedia": "Wikipedia"}

        def add(hits):
            for rank, h in enumerate(hits):
                key = h["url"].split("#")[0].rstrip("/")
                if key not in found:
                    found[key] = {**h, "score": 0.0, "domain": _domain(h["url"])}
                found[key]["score"] += 1.0 / (rank + 1)

        with httpx.Client(headers=UA, timeout=20, follow_redirects=True) as client:
            def search(q):
                q["status"] = "searching"
                return q, *find_pages(q["q"], client, prefer_hosted)

            # Hosted searches take seconds each, so three run at once; DuckDuckGo calls queue on a lock
            with ThreadPoolExecutor(max_workers=5 if responses_client.configured() else 1) as pool:
                futures = [pool.submit(search, q) for q in self.detail["queries"]]
                for n, future in enumerate(as_completed(futures)):
                    q, hits, engine = future.result()
                    q["status"], q["results"], q["engine"] = "done", len(hits), names[engine]
                    engines.add(names[engine])
                    self.detail["search_engine"] = ", ".join(sorted(engines))
                    add(hits)
                    self._log(8 + int(22 * (n + 1) / len(queries)), f"Searched: {q['q']} ({len(hits)} pages, {names[engine]})")

            # Best-ranked pages, at most two per site, so one outlet cannot dominate
            per_site, picked = {}, []
            for s in sorted(found.values(), key=lambda s: -s["score"]):
                if per_site.get(s["domain"], 0) < 2:
                    per_site[s["domain"]] = per_site.get(s["domain"], 0) + 1
                    picked.append(s)
                if len(picked) >= MAX_SOURCES:
                    break
            sources = [{"id": i + 1, "title": s["title"], "url": s["url"], "domain": s["domain"],
                        "snippet": s.get("snippet", ""), "status": "queued", "facts": []} for i, s in enumerate(picked)]
            self.detail["sources"] = [self._public(s) for s in sources]
            self._log(32, f"Reading {len(sources)} sources", "read")

            decision = plan.get("decision") or self.prompt

            def work(src):
                src["status"] = "reading"
                text = fetch_page(src["url"], client)
                if len(text) < 300:
                    src["status"] = "unreadable"
                    return src
                try:
                    src["facts"] = extract_facts(decision, src["title"], text, self.summarizer)
                    src["status"] = "read"
                except Exception as exc:  # one bad page must not stop the run
                    logger.warning(f"Extraction failed for {src['url']}: {exc}")
                    src["status"] = "failed"
                return src

            done = 0
            with ThreadPoolExecutor(max_workers=4) as pool:
                for future in as_completed([pool.submit(work, s) for s in sources]):
                    src = future.result()
                    done += 1
                    self.detail["sources"] = [self._public(s) for s in sources]
                    self.detail["facts"] = sum(len(s["facts"]) for s in sources)
                    self._log(32 + int(43 * done / max(1, len(sources))),
                              f"{src['domain']}: {len(src['facts'])} verified facts" if src["status"] == "read"
                              else f"{src['domain']}: {src['status']}")

        useful = [s for s in sources if s["facts"]]
        if not useful:
            raise RuntimeError("No source yielded verifiable facts; try a more specific prompt")
        self._log(78, f"Writing the brief from {self.detail['facts']} verified facts", "write")
        messages = [
            {"role": "system", "content": BRIEF_SYSTEM},
            {"role": "user", "content": f"{self.context()}\n\nPlan: {json.dumps(self.detail['plan'])}\n\n"
                                        f"Facts (cite by the number in brackets):\n{_facts_block(useful)}"},
        ]
        raw = self.llm.chat_json(messages=messages, temperature=0.3, max_tokens=8000, max_attempts=2) or {}
        brief = clean_brief(raw, useful, plan)
        if not brief["roles"]:
            # One pointed retry: models sometimes drop the longest list
            logger.warning(f"Brief without roles (keys: {sorted(raw)[:12]}); asking again")
            self._log(88, "The draft had no roles; asking the writer again")
            raw = self.llm.chat_json(messages=messages + [
                {"role": "assistant", "content": json.dumps(raw)[:6000]},
                {"role": "user", "content": "That JSON has no \"roles\" list. Return the complete JSON object again, "
                                            "with all fields and 8 to 12 roles."},
            ], temperature=0.2, max_tokens=8000, max_attempts=2) or {}
            brief = clean_brief(raw, useful, plan)
        if not brief["roles"] or not brief["decision"]:
            logger.error(f"Brief unusable; keys returned: {sorted(raw)[:12]}")
            raise RuntimeError("The brief came back without roles or a decision")
        markdown = render_brief(brief, useful)
        requirement = brief["requirement"] or (
            f"Simulate how stakeholders react to: {brief['event'] or brief['decision']} "
            f"Predict whether {plan.get('actor') or 'the decision-maker'} should "
            f"{' or '.join(brief['options']) or 'go ahead'}, and which assumptions the outcome depends on.")
        self._log(100, f"Brief ready: {len(brief['roles'])} roles, {len(brief['key_numbers'])} sourced numbers, "
                       f"{len(useful)} sources", "done")
        return {"brief": brief, "markdown": markdown, "requirement": requirement,
                "sources": [self._public(s, facts=True) for s in useful],
                "stats": {"queries": len(queries), "sources_read": sum(s["status"] == "read" for s in sources),
                          "facts": self.detail["facts"], "numbers_dropped": brief["dropped_numbers"]}}

    @staticmethod
    def _public(s: dict, facts: bool = False) -> dict:
        out = {k: s[k] for k in ("id", "title", "url", "domain", "status")}
        out["fact_count"] = len(s["facts"])
        if facts:
            out["facts"] = s["facts"]
        return out
