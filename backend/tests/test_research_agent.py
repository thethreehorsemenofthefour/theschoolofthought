"""Research agent helpers: quotes must be in the page, numbers must be in a quote, the brief renders in order."""

from app.services import research_agent as ra

PAGE = ("The Bank of England said on Tuesday that systemic stablecoins would face a holding limit of "
        "£20,000 per individual. Issuers would have to back at least 40% of reserves with central bank deposits.")


def test_quote_must_appear_in_the_page():
    assert ra.quote_in("systemic stablecoins would face a holding limit of £20,000 per individual", PAGE)
    assert ra.quote_in("Systemic  stablecoins would face a HOLDING limit of £20,000 per individual.", PAGE)
    assert not ra.quote_in("stablecoins would face a holding limit of £10,000", PAGE)
    assert not ra.quote_in("holding limit", PAGE)  # too short to count


def sources():
    return [{"id": 1, "title": "BoE consultation", "url": "https://boe.example/c", "domain": "boe.example",
             "facts": [{"claim": "Holding limit", "quote": "a holding limit of £20,000 per individual", "kind": "number"}]},
            {"id": 2, "title": "Unused", "url": "https://x.example", "domain": "x.example", "facts": []}]


def test_clean_brief_drops_unbacked_numbers_and_unknown_citations():
    raw = {"title": "GBP stablecoin", "decision": "Should the bank issue one?", "options": ["Issue", "Wait"],
           "background": [{"text": "The BoE plans limits.", "sources": [1, 9]}],
           "key_numbers": [{"metric": "Holding limit", "value": "£20,000", "source": 1},
                           {"metric": "Market size", "value": "£4bn", "source": 1},
                           {"metric": "Reserve share", "value": "40%", "source": 7}],
           "roles": [{"name": "Bank of England", "kind": "organisation"}, {"name": ""}],
           "assumptions": ["Limits stay at £20,000"], "event": "The bank announces a pilot."}
    brief = ra.clean_brief(raw, sources(), {})
    assert [n["value"] for n in brief["key_numbers"]] == ["£20,000"]
    assert brief["dropped_numbers"] == 2
    assert brief["background"][0]["sources"] == [1]
    assert [r["name"] for r in brief["roles"]] == ["Bank of England"]


def test_rendered_brief_has_the_sections_the_pipeline_reads():
    brief = ra.clean_brief({"title": "GBP stablecoin", "decision": "Should the bank issue one?",
                            "options": ["Issue", "Wait"], "background": [{"text": "Limits planned.", "sources": [1]}],
                            "key_numbers": [{"metric": "Holding limit", "value": "£20,000", "source": 1}],
                            "roles": [{"name": "Bank of England", "kind": "organisation", "description": "Regulator",
                                       "wants": "Stability", "reaction": "Cautious"}],
                            "assumptions": ["Limits stay"], "event": "Pilot announced."}, sources(), {})
    md = ra.render_brief(brief, sources())
    heads = [line for line in md.splitlines() if line.startswith("#")]
    assert heads == ["# Market brief: GBP stablecoin", "## The decision", "## Background", "## Key numbers",
                     "## Who is involved", "## Key assumptions to test",
                     "## The announcement that starts the simulation", "## Sources"]
    assert "| Holding limit | £20,000 | [S1] |" in md
    assert "- A1: Limits stay" in md
    assert "[S2]" not in md  # sources without facts are not listed


def test_research_prompts_carry_todays_date():
    run = ra.ResearchRun("Should a UK bank issue a GBP stablecoin?", [], llm=None, report=lambda *a: None)
    assert ra.today() in run.context()


class FakeReply:
    def __init__(self, status, text):
        self.status_code, self.text = status, text


class FakeClient:
    def __init__(self, reply):
        self.reply, self.posts = reply, 0

    def post(self, *a, **k):
        self.posts += 1
        return self.reply

    def get(self, *a, **k):
        raise ra.httpx.HTTPError("no wikipedia in tests")


def test_bot_check_pauses_duckduckgo(monkeypatch):
    monkeypatch.setattr(ra.time, "sleep", lambda s: None)
    monkeypatch.setitem(ra._DDG, "blocked_until", 0.0)
    client = FakeClient(FakeReply(202, "<html>anomaly detected</html>"))
    assert ra.ddg_search("e-bike market", client) == []
    assert ra.ddg_blocked()
    assert ra.ddg_search("again", client) == [] and client.posts == 1  # not asked again while paused


def test_search_order_follows_the_profile(monkeypatch):
    monkeypatch.setattr(ra.responses_client, "configured", lambda: True)
    monkeypatch.setattr(ra, "hosted_web_search", lambda q: [{"title": "H", "url": "https://h.example/a", "snippet": ""}])
    monkeypatch.setattr(ra, "ddg_search", lambda q, c: [{"title": "D", "url": "https://d.example/a", "snippet": ""}])
    assert ra.find_pages("q", None, prefer_hosted=True)[1] == "hosted"
    assert ra.find_pages("q", None, prefer_hosted=False)[1] == "duckduckgo"
    monkeypatch.setattr(ra, "ddg_search", lambda q, c: [])  # blocked or empty: hosted search steps in
    assert ra.find_pages("q", None, prefer_hosted=False)[1] == "hosted"


def test_wrapped_brief_and_role_aliases_are_accepted():
    raw = {"brief": {"decision": "Should the bank issue one?", "stakeholders": [{"name": "Bank of England"}]}}
    brief = ra.clean_brief(raw, sources(), {})
    assert brief["decision"] == "Should the bank issue one?"
    assert [r["name"] for r in brief["roles"]] == ["Bank of England"]


def test_citations_written_as_labels_still_count():
    raw = {"decision": "d", "roles": [{"name": "Bank of England"}],
           "background": [{"text": "Limits planned.", "sources": ["S1", "[S1]", 2]}],
           "key_numbers": [{"metric": "Holding limit", "value": "£20,000.", "source": "[S1]"},
                           {"metric": "Same, uncited", "value": "£20,000", "source": None},
                           {"metric": "Wrong source", "value": "£20,000", "source": 2}]}
    brief = ra.clean_brief(raw, sources(), {})
    assert brief["background"][0]["sources"] == [1, 2]
    assert [(n["metric"], n["source"]) for n in brief["key_numbers"]] == [("Holding limit", 1), ("Same, uncited", 1)]
    assert brief["removed_numbers"] == [{"metric": "Wrong source", "value": "£20,000"}]  # a real citation that does not hold it


def test_roles_render_with_their_entity_type():
    brief = ra.clean_brief({"decision": "d", "roles": [{"name": "CEX-DEX arbitrageurs", "type": "Arbitrageur", "kind": "group",
                                                        "description": "Trade stale quotes"}]}, sources(), {})
    assert brief["roles"][0]["type"] == "Arbitrageur"
    assert "- **CEX-DEX arbitrageurs** (Arbitrageur): Trade stale quotes." in ra.render_brief(brief, sources())
