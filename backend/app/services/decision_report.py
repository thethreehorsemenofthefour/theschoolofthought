"""Decision analysis report, built in code from the audit trail and the brief.

The free-form report agent narrated agents' posts and treated their approval as
evidence. This module replaces that for decision questions:

- decision rules that hold without data the brief lacks (break-even net capture,
  and how much a quarter of waiting must buy),
- a small financial model with every input labelled (from the brief, or a placeholder),
  and the options compared on the same inputs over the same horizon,
- stress tests that say which assumptions act on which part of the economics,
- what the simulation actually recorded, with verbatim quotes and record ids,
- checks that the simulation is not just confirming its own setup.

A recommendation is only made when the economics come from the brief, not from
placeholders. The local model is only used to read numbers out of the brief, and
each number it returns must be backed by a quote that appears in the brief.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from typing import Callable, Optional

WORLD_NAMES = {"twitter": "Info Plaza", "reddit": "Topic Community"}
DAYS_PER_QUARTER = 91
QUOTE_ACTIONS = {"CREATE_POST", "CREATE_COMMENT", "QUOTE_POST", "INTERVIEW"}


# ═══════════════════════════════════════════════════════════════
# Financial model
# ═══════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class ModelInput:
    key: str
    label: str
    value: float
    unit: str  # usd, usd/day, bps, share, factor, rate, quarters
    source: str = "placeholder"  # brief | placeholder | derived
    quote: str = ""
    note: str = ""


DEFAULT_INPUTS = (
    ModelInput("daily_volume_usd", "On-chain SOL-USDC aggregator volume per day", 1_000_000_000, "usd/day",
               note="replace with Jupiter or desk data"),
    ModelInput("target_share", "Share of aggregator flow the AMM wins", 0.10, "share"),
    ModelInput("ramp_first_quarter", "Average share in the launch quarter, as a fraction of the target", 0.5, "factor",
               source="derived", note="linear ramp to the target within one quarter"),
    ModelInput("gross_capture_bps", "Spread and fees earned per dollar traded", 1.0, "bps",
               note="replace with the desk's quote backtest"),
    ModelInput("adverse_selection_bps", "Lost to arbitrageurs and informed flow per dollar traded", 0.6, "bps",
               note="replace with the desk's markout analysis"),
    ModelInput("fixed_cost_quarter_usd", "Infrastructure, priority fees and staff per quarter", 750_000, "usd"),
    ModelInput("inventory_usd", "Inventory held on-chain", 25_000_000, "usd"),
    ModelInput("capital_cost_annual", "Annual cost of that capital", 0.08, "rate"),
    ModelInput("wait_share_factor", "Share a launch one quarter later reaches, relative to launching now", 0.8, "factor",
               note="incumbents get a quarter to entrench"),
    ModelInput("wait_capture_gain_bps", "Net capture gained from a quarter of extra testing", 0.1, "bps",
               note="what waiting buys"),
    ModelInput("horizon_quarters", "Quarters compared", 4, "quarters", source="derived"),
)

OPTIONS = (
    ("launch_now", "Launch this quarter"),
    ("wait", "Wait one quarter, then launch"),
    ("coinbase_only", "Coinbase only, no AMM"),
)
OPTION_NAMES = dict(OPTIONS)
# The economic inputs; when most are placeholders no recommendation is made
ECONOMIC_KEYS = ("daily_volume_usd", "target_share", "gross_capture_bps", "adverse_selection_bps",
                 "fixed_cost_quarter_usd", "inventory_usd", "capital_cost_annual")
MAX_PLACEHOLDERS_FOR_ADVICE = 2


def values(inputs) -> dict:
    return {i.key: i.value for i in inputs}


def quarter_pnl(v: dict, option: str) -> list[float]:
    """Incremental P&L per quarter from the AMM, on top of Coinbase quoting (same in every option)."""
    horizon = int(v["horizon_quarters"])
    stop_after = int(v.get("stop_after_quarter") or horizon)
    start = {"launch_now": 1, "wait": 2}.get(option)
    out = []
    for quarter in range(1, horizon + 1):
        if start is None or quarter < start or quarter > stop_after:
            out.append(0.0)
            continue
        share = v["target_share"] * (v["wait_share_factor"] if option == "wait" else 1.0)
        if quarter == start:
            share *= v["ramp_first_quarter"]
        net = v["gross_capture_bps"] - v["adverse_selection_bps"] + (v["wait_capture_gain_bps"] if option == "wait" else 0.0)
        volume = v["daily_volume_usd"] * DAYS_PER_QUARTER * share
        out.append(volume * net / 1e4 - v["fixed_cost_quarter_usd"] - v["inventory_usd"] * v["capital_cost_annual"] / 4)
    return out


def evaluate(v: dict) -> dict:
    results = {key: {"quarters": quarter_pnl(v, key)} for key, _ in OPTIONS}
    for r in results.values():
        r["total"] = sum(r["quarters"])
    # Ties go to the option that commits less
    order = {"coinbase_only": 0, "wait": 1, "launch_now": 2}
    best = max(results, key=lambda k: (round(results[k]["total"], 2), -order[k]))
    return {"options": results, "best": best}


def fixed_per_quarter(v: dict) -> float:
    return v["fixed_cost_quarter_usd"] + v["inventory_usd"] * v["capital_cost_annual"] / 4


def break_evens(v: dict) -> dict:
    """Steady-state thresholds for launching now, and what waiting must buy to catch up."""
    fixed = fixed_per_quarter(v)
    steady_volume = v["daily_volume_usd"] * DAYS_PER_QUARTER * v["target_share"]
    needed = fixed / steady_volume * 1e4 if steady_volume else float("inf")
    net = v["gross_capture_bps"] - v["adverse_selection_bps"]
    return {
        "fixed_per_quarter": fixed,
        "net_needed_bps": needed,
        "net_bps": net,
        "max_adverse_bps": v["gross_capture_bps"] - needed,
        "min_daily_volume": (fixed / (DAYS_PER_QUARTER * v["target_share"] * net / 1e4)
                             if net > 0 and v["target_share"] > 0 else None),
        "min_share": fixed / (v["daily_volume_usd"] * DAYS_PER_QUARTER * net / 1e4) if net > 0 and v["daily_volume_usd"] > 0 else None,
        "gain_to_match_bps": (gain_needed(net, needed, v["wait_share_factor"], int(v["horizon_quarters"]),
                                          v["ramp_first_quarter"]) if net > needed else None),
    }


def gain_needed(net: float, breakeven: float, share_factor: float, horizon: int = 4, ramp: float = 0.5) -> float:
    """Net capture (bps) a quarter of waiting must add for a later launch to tie launching now.

    From the model: launching now earns ((H-1)+ramp)*Vol*n - H*K and a launch one quarter
    later ((H-2)+ramp)*w*Vol*(n+gain) - (H-1)*K. Dividing by Vol leaves only the net
    capture n, its break-even b = K/Vol and the share factor w, so the rule holds at
    any volume and cost level.
    """
    return ((horizon - 1 + ramp) * net - breakeven) / ((horizon - 2 + ramp) * share_factor) - net


GRID_VOLUMES = (0.5e9, 1e9, 2e9, 4e9)
GRID_COSTS = (0.5e6, 1e6, 2e6, 4e6)


def breakeven_grid(share: float, volumes=GRID_VOLUMES, costs=GRID_COSTS) -> list[list[float]]:
    """Net capture (bps) needed at a share of flow: daily volume (rows) x fixed cost per quarter (columns)."""
    return [[c / (vol * DAYS_PER_QUARTER * share) * 1e4 for c in costs] for vol in volumes]


TIMING_MARGINS = (1.25, 1.5, 2.0, 3.0)  # net capture as a multiple of break-even
TIMING_SHARES = (1.0, 0.8, 0.6)


def timing_table(horizon: int = 4, ramp: float = 0.5) -> list[tuple[float, list[float]]]:
    """Gain waiting must deliver, as a fraction of today's net capture, per share factor and margin."""
    return [(w, [gain_needed(m, 1.0, w, horizon, ramp) / m for m in TIMING_MARGINS]) for w in TIMING_SHARES]


# Illustrative stress per assumption, matched by what the assumption talks about
STRESSES = (
    (r"\bvolume", "volume falls 40%", "volume", lambda v: {"daily_volume_usd": v["daily_volume_usd"] * 0.6}),
    (r"\bfee", "incumbents cut fees by 0.3 bps", "net capture",
     lambda v: {"gross_capture_bps": v["gross_capture_bps"] - 0.3}),
    (r"rout|aggregat", "routing wins half the target share", "share", lambda v: {"target_share": v["target_share"] * 0.5}),
    (r"quote update|picked off|fast enough|latenc", "quotes are picked off 0.4 bps more", "net capture",
     lambda v: {"adverse_selection_bps": v["adverse_selection_bps"] + 0.4}),
    (r"reference price", "0.2 bps more adverse selection", "net capture",
     lambda v: {"adverse_selection_bps": v["adverse_selection_bps"] + 0.2}),
    (r"\brule|regulat|complian", "the AMM must stop after two quarters", "how long it runs",
     lambda v: {"stop_after_quarter": 2}),
    (r"volatil", "adverse selection ×1.5", "net capture",
     lambda v: {"adverse_selection_bps": v["adverse_selection_bps"] * 1.5}),
    (r"inventory|capital", "inventory caps share at half the target", "share",
     lambda v: {"target_share": v["target_share"] * 0.5}),
)


def stress_for(text: str):
    return next((s for s in STRESSES if re.search(s[0], (text or "").lower())), None)


def stress_tests(v: dict, assumptions: list[dict]) -> list[dict]:
    base = evaluate(v)
    rows = []
    for a in assumptions:
        stress = stress_for(a.get("text"))
        if not stress:
            rows.append({"id": a.get("id"), "text": a.get("text"), "stress": None})
            continue
        stressed = dict(v, **stress[3](v))
        result = evaluate(stressed)
        rows.append({"id": a.get("id"), "text": a.get("text"), "stress": stress[1], "acts_on": stress[2],
                     "net": stressed["gross_capture_bps"] - stressed["adverse_selection_bps"],
                     "breakeven": break_evens(stressed)["net_needed_bps"], "best": result["best"],
                     "flips": result["best"] != base["best"], "now_total": result["options"]["launch_now"]["total"]})
    return rows


# ═══════════════════════════════════════════════════════════════
# Inputs from the brief (quote-checked)
# ═══════════════════════════════════════════════════════════════

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _numbers(text: str) -> list[float]:
    found = []
    for raw, suffix in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(%|bps|k|m|bn|b|million|billion)?", text.lower()):
        try:
            n = float(raw.replace(",", ""))
        except ValueError:
            continue
        scale = {"k": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9}.get(suffix or "", 1)
        found.append(n / 100 if suffix == "%" else n * scale)
    return found


def checked_input(inp: ModelInput, value, quote: str, brief: str) -> Optional[ModelInput]:
    """Accept a value read from the brief only if its quote is in the brief and states that number."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if inp.unit in ("share", "rate") and value > 1:
        value /= 100
    quote = (quote or "").strip()
    if not quote or _norm(quote) not in _norm(brief):
        return None
    if not any(abs(n - value) <= 1e-9 + abs(value) * 1e-6 for n in _numbers(quote)):
        return None
    return replace(inp, value=value, source="brief", quote=quote, note="")


SHARE_PATTERN = re.compile(r"[^.\n]*?(\d+(?:\.\d+)?)\s*%\s+of\s+(?:\w+\s+){0,2}(?:flow|volume|market)[^.\n]*", re.I)


def inputs_from_brief(brief: str, llm=None, log: Callable[[str], None] = lambda m: None) -> list[ModelInput]:
    inputs = {i.key: i for i in DEFAULT_INPUTS}
    if not brief:
        return list(inputs.values())
    if llm is not None:
        asked = [i for i in DEFAULT_INPUTS if i.source == "placeholder"]
        listing = "\n".join(f"- {i.key}: {i.label} ({i.unit})" for i in asked)
        try:
            raw = llm.chat_json(messages=[
                {"role": "system", "content": (
                    "You read a business brief and copy out numbers it states. Return JSON "
                    '{"inputs": [{"key": ..., "value": number, "quote": "exact sentence fragment from the brief"}]}. '
                    "Only include a key when the brief states that number explicitly. Never estimate or guess. "
                    "Shares and rates as fractions (10% -> 0.1). Return an empty list if nothing is stated.")},
                {"role": "user", "content": f"Keys:\n{listing}\n\nBrief:\n{brief[:6000]}"},
            ], temperature=0.0, max_tokens=800)
            items = raw.get("inputs", []) if isinstance(raw, dict) else []
            for item in items if isinstance(items, list) else []:
                key = item.get("key") if isinstance(item, dict) else None
                if key in inputs and inputs[key].source == "placeholder":
                    accepted = checked_input(inputs[key], item.get("value"), item.get("quote"), brief)
                    if accepted:
                        inputs[key] = accepted
                        log(f"From the brief: {key} = {accepted.value:g}")
                    else:
                        log(f"Ignored {key}={item.get('value')!r}: its quote is not in the brief or does not state it")
        except Exception as exc:  # the model is optional; placeholders stay labelled
            log(f"Reading numbers from the brief failed: {exc}")
    if inputs["target_share"].source == "placeholder":
        match = SHARE_PATTERN.search(brief)
        if match:
            accepted = checked_input(inputs["target_share"], float(match.group(1)) / 100, match.group(0).strip(), brief)
            if accepted:
                inputs["target_share"] = accepted
    return list(inputs.values())


# ═══════════════════════════════════════════════════════════════
# Evidence from the audit trail
# ═══════════════════════════════════════════════════════════════

ROLE_WORDS = re.compile(r"\b(operators?|arbitrageurs?|officer|analyst|commentator|order book|traders?|desk|validators?|"
                        r"searchers?|researcher|manager)\b", re.I)


def world(platform) -> str:
    return WORLD_NAMES.get(platform, platform or "simulation")


def evidence(view: dict, brief: str = "") -> dict:
    """Summarise what the agents did: stance on the audit question, its reliability, quotes, influence."""
    decisions = [d for d in view.get("decisions", []) if d.get("summary_source") == "model"]
    tagged = [d for d in decisions if isinstance((d.get("annotation") or {}).get("stance"), (int, float))]
    stances = [d["annotation"]["stance"] for d in tagged]
    rounds = sorted({d["round"] for d in decisions if d.get("round") is not None})
    mid = rounds[len(rounds) // 2] if rounds else 0
    early = [d["annotation"]["stance"] for d in tagged if d.get("round") is not None and d["round"] < mid]
    late = [d["annotation"]["stance"] for d in tagged if d.get("round") is not None and d["round"] >= mid]

    per_agent = defaultdict(list)
    for d in tagged:
        per_agent[d["agent_id"]].append(d["annotation"]["stance"])
    multi = {a: s for a, s in per_agent.items() if len(s) >= 2}
    flippers = [a for a, s in multi.items() if max(s) > 0 and min(s) < 0]
    names = {d["agent_id"]: d.get("agent") or f"agent {d['agent_id']}" for d in decisions}

    assumption_rows = []
    for a in view.get("assumptions", []):
        cited = [d["annotation"]["stance"] for d in tagged if a["id"] in (d["annotation"].get("assumptions") or [])]
        assumption_rows.append({"id": a["id"], "text": a["text"], "n": len(cited),
                                "mean": statistics.mean(cited) if cited else None})

    influence = view.get("influence") or {}
    received = Counter()
    for e in influence.get("edges", []):
        received[e["source"]] += e["count"]

    # Organisations from the brief playing themselves (roles like "arbitrageurs" are not named entities)
    brief_l = (brief or "").lower()
    real_names = sorted({n for n in names.values()
                         if re.sub(r"\s*\(.*\)", "", n).lower() in brief_l and not ROLE_WORDS.search(n) and n[:1].isupper()})
    # Agents writing as someone else ("At The Desk, we ..." posted by Coinbase)
    drift = []
    others = [n for n in names.values() if len(n) > 3]
    for d in decisions:
        own = (d.get("agent") or "").lower()
        m = re.match(r"\s*(?:at|we at|here at)\s+([^,]{3,60}),\s*we\b", d.get("content") or "", re.I)
        if m:
            speaker = m.group(1).strip().lower()
            if speaker != own and any(speaker == o.lower() for o in others):
                drift.append(d)
    return {
        "question": view.get("question"),
        "assumptions": view.get("assumptions", []),
        "decisions": decisions,
        "n_decisions": len(decisions),
        "n_agents": len(names),
        "rounds": rounds,
        "worlds": sorted({world(d.get("platform")) for d in decisions}),
        "actions": Counter(d["action"] for d in decisions),
        "tally": {"for": sum(1 for s in stances if s > 0), "against": sum(1 for s in stances if s < 0),
                  "neutral": sum(1 for s in stances if s == 0)},
        "mean": statistics.mean(stances) if stances else None,
        "early_mean": statistics.mean(early) if early else None,
        "late_mean": statistics.mean(late) if late else None,
        "graded": len({round(s, 2) for s in stances}) > 3,
        "flippers": [names[a] for a in flippers],
        "agents_with_repeats": len(multi),
        "tagger": sorted({d["annotation"].get("model") for d in tagged if d["annotation"].get("model")}),
        "assumption_rows": assumption_rows,
        "top_influencers": [(names.get(a, f"agent {a}"), n) for a, n in received.most_common(3)],
        "reactions": influence.get("reactions") or {},
        "names": names,
        "real_names": real_names,
        "drift": drift,
        "capture_errors": len(view.get("capture_errors") or []),
        "all_decisions": view.get("decisions", []),
        "refused": sum(1 for d in view.get("decisions", [])
                       if (d.get("outcome") or {}).get("success") is False and (d.get("outcome") or {}).get("error")),
    }


def pick_quotes(ev: dict, limit: int = 3) -> list[dict]:
    """Verbatim posts: the most reacted-to for and against, plus one about fees, defence or routing."""
    pool = [d for d in ev["decisions"] if d.get("action") in QUOTE_ACTIONS and len((d.get("content") or "").strip()) >= 40]
    size = lambda d: len(ev["reactions"].get(d["event_id"], []))
    stance = lambda d: (d.get("annotation") or {}).get("stance")
    picks, seen = [], set()

    def take(candidates, why):
        for d in sorted(candidates, key=lambda d: (-size(d), d.get("round") or 0)):
            if d["event_id"] not in seen:
                seen.add(d["event_id"])
                picks.append({"decision": d, "why": why, "reactions": size(d)})
                return

    take([d for d in pool if (stance(d) or 0) > 0], "tagged for")
    take([d for d in pool if (stance(d) or 0) < 0], "tagged against")
    take(pool, "most reacted to")
    return picks[:limit]


def quote_block(pick: dict) -> str:
    d = pick["decision"]
    text = re.sub(r"\s+", " ", d.get("content") or "").strip()
    if len(text) > 280:
        text = text[:277].rstrip() + "…"
    who = d.get("agent") or f"agent {d.get('agent_id')}"
    react = f", {pick['reactions']} reactions" if pick["reactions"] else ""
    return (f"> \"{text}\"\n\n"
            f"Simulated agent **{who}** · {world(d.get('platform'))}, round {d.get('round')} · "
            f"{pick['why']}{react} · record `{d['event_id'][:10]}`")


# ═══════════════════════════════════════════════════════════════
# Rendering
# ═══════════════════════════════════════════════════════════════

def money(x: Optional[float]) -> str:
    if x is None:
        return "n/a"
    sign = "−" if x < 0 else ""
    x = abs(x)
    trim = lambda n: f"{n:.2f}".rstrip("0").rstrip(".")
    if x >= 1e9:
        return f"{sign}${trim(x / 1e9)}B"
    if x >= 1e6:
        return f"{sign}${trim(x / 1e6)}M"
    if x >= 1e3:
        return f"{sign}${x / 1e3:.0f}k"
    return f"{sign}${x:.0f}"


def fmt_input(i: ModelInput) -> str:
    if i.unit in ("usd", "usd/day"):
        return money(i.value) + ("/day" if i.unit == "usd/day" else "")
    if i.unit == "bps":
        return f"{i.value:g} bps"
    if i.unit in ("share", "rate"):
        return f"{i.value * 100:g}%"
    if i.unit == "factor":
        return f"×{i.value:g}"
    return f"{i.value:g}"


def signed(x: Optional[float]) -> str:
    return "n/a" if x is None else f"{x:+.2f}"


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _quote_excerpt(quote: str, value: float) -> str:
    """The part of a brief quote around the number it states."""
    m = re.search(rf"{value * 100:g}\s*%|{value:g}", quote)
    if not m or len(quote) <= 90:
        return quote
    start = max(0, m.start() - 40)
    return ("…" if start else "") + quote[start:m.end() + 40].strip() + ("…" if m.end() + 40 < len(quote) else "")


def _source(i: ModelInput) -> str:
    if i.source == "brief":
        return f"brief: \"{_quote_excerpt(i.quote, i.value)}\""
    if i.source == "derived":
        return f"modelling choice ({i.note})" if i.note else "modelling choice"
    return f"**placeholder**, {i.note}" if i.note else "**placeholder**"


def is_market_making(requirement: str, brief: str) -> bool:
    return bool(re.search(r"\bAMM\b|market[- ]mak|quoting|liquidity provi", f"{requirement}\n{brief}", re.I))


@dataclass
class DecisionAnalysis:
    requirement: str
    inputs: list
    ev: dict
    model: bool = True

    @property
    def v(self) -> dict:
        return values(self.inputs)

    def placeholders(self) -> list:
        return [i for i in self.inputs if i.key in ECONOMIC_KEYS and i.source == "placeholder"]

    def advises(self) -> bool:
        """A recommendation needs economics from the brief, not from placeholders."""
        return self.model and len(self.placeholders()) <= MAX_PLACEHOLDERS_FOR_ADVICE

    # ---- sections -------------------------------------------------
    def sections(self) -> list[tuple[str, str]]:
        out = [("Verdict", self.verdict())]
        if self.model:
            out += [("Decision rules", self.rules()),
                    ("Worked example: the options on the same inputs", self.example()),
                    ("Assumptions and what they act on", self.drivers())]
        out += [("What the simulation shows", self.simulation()),
                ("Limits of this analysis", self.limits())]
        return out

    def title(self) -> str:
        return f"Decision analysis: {self.ev.get('question') or 'the decision'}"

    def summary(self) -> str:
        if not self.model:
            return "No recommendation: the simulation shows reactions, and this decision needs an economic model with data."
        if self.advises():
            result = evaluate(self.v)
            return (f"{OPTION_NAMES[result['best']]} ({money(result['options'][result['best']]['total'])} over "
                    f"{int(self.v['horizon_quarters'])} quarters against Coinbase only), from inputs in the brief.")
        share = self.v["target_share"]
        least = min(dict(timing_table(int(self.v["horizon_quarters"]), self.v["ramp_first_quarter"]))[0.8])
        return (f"No go/no-go from this brief: it has no volume, spread or cost figures. Launch only if net capture beats "
                f"break-even at {pct(share)} of flow; if it does, launch now unless a quarter of testing would lift net "
                f"capture by {pct(least)} or more (if waiting costs a fifth of the share).")

    def verdict(self) -> str:
        if not self.model:
            return "\n\n".join([
                "**No recommendation.** This decision needs an economic model with the decision-maker's own numbers; "
                "the simulation only shows how simulated participants reacted.",
                self._simulation_line()])
        return self._advice() if self.advises() else self._rules_verdict()

    def _rules_verdict(self) -> str:
        v = self.v
        share = v["target_share"]
        share_src = next(i for i in self.inputs if i.key == "target_share")
        grid = breakeven_grid(share)
        timing = dict(timing_table(int(v["horizon_quarters"]), v["ramp_first_quarter"]))
        lo, hi = min(timing[0.8]), max(timing[0.8])
        lo1, hi1 = min(timing[1.0]), max(timing[1.0])
        acts = defaultdict(list)
        for a in self.ev["assumptions"]:
            s = stress_for(a.get("text"))
            if s:
                acts[s[2]].append(a["id"])
        lines = [
            "**No go/no-go from this brief alone.** "
            + (f"It sets the target ({pct(share)} of aggregator flow) but " if share_src.source == "brief" else "It ")
            + "gives no volume, spread, cost or capital figures, so it cannot show that any option makes money. "
              "The decision comes down to two things the desk can measure:",
            "\n".join([
                f"1. **Launch at all?** Only if net capture per dollar traded (spread earned minus adverse selection) "
                f"beats the break-even for the desk's costs. At {pct(share)} of flow, $1B a day and $1M of fixed cost "
                f"per quarter need {grid[1][1]:.2f} bps; $2B a day needs {grid[2][1]:.2f} bps (full table below).",
                f"2. **Now or a quarter later?** If it clears break-even, launching now wins unless a quarter of extra "
                f"testing lifts net capture by {pct(lo)}–{pct(hi)} when waiting costs a fifth of the share, or "
                f"{pct(lo1)}–{pct(hi1)} even if it costs no share. Waiting gives up a quarter of earnings that later "
                f"quarters have to make back.",
            ]),
            "- **Coinbase quoting is not the alternative.** It continues in every option; running an AMM does not "
            "require stopping it, so the choice is only about the AMM and its timing.",
        ]
        if acts:
            lines.append("- **What the assumptions act on:** "
                         + "; ".join(f"{', '.join(ids)} on {what}" for what, ids in acts.items()) + ".")
        lines.append(self._simulation_line())
        lines.append("**To make this decidable:** the desk's quote backtest (spread captured) and markouts (adverse "
                     "selection), Jupiter's SOL-USDC volume, and the cost and inventory plan. With those, the two "
                     "rules give the answer directly.")
        return "\n\n".join(lines)

    def _advice(self) -> str:
        v = self.v
        result, be = evaluate(v), break_evens(v)
        best = result["best"]
        lines = [f"**Recommendation: {OPTION_NAMES[best].lower()}.** Coinbase quoting continues in every option.",
                 f"- Over {int(v['horizon_quarters'])} quarters the AMM adds {money(result['options']['launch_now']['total'])} "
                 f"if launched now and {money(result['options']['wait']['total'])} if launched a quarter later.",
                 f"- It needs {be['net_needed_bps']:.2f} bps net capture; the brief's numbers give {be['net_bps']:.2f} bps."]
        if be["gain_to_match_bps"] is not None:
            lines.append(f"- Waiting would have to add {be['gain_to_match_bps']:.2f} bps of net capture to catch up.")
        flips = [s for s in stress_tests(v, self.ev["assumptions"]) if s.get("flips")]
        if flips:
            lines.append("- Assumptions that flip it when they fail: "
                         + "; ".join(f"{s['id']} ({s['stress']})" for s in flips) + ".")
        lines.append(self._simulation_line())
        return "\n\n".join(lines)

    def _simulation_line(self) -> str:
        ev = self.ev
        t = ev["tally"]
        return (f"**The simulation does not decide this.** It played out one scenario, the announcement in the brief. "
                f"{t['for']} agent decisions were tagged for launching this quarter, {t['against']} against and "
                f"{t['neutral']} neutral, but {len(ev['flippers'])} of {ev['agents_with_repeats']} agents switched "
                f"between for and against, so the tags are weak. Agents agreeing is not evidence that an option makes "
                f"money, so it plays no part in the rules above.")

    def rules(self) -> str:
        v = self.v
        share = v["target_share"]
        grid = breakeven_grid(share)
        head = "| Daily volume | " + " | ".join(f"{money(c)}/quarter" for c in GRID_COSTS) + " |"
        rows = [head, "|---|" + "---|" * len(GRID_COSTS)]
        rows += [f"| {money(vol)} | " + " | ".join(f"{x:.2f}" for x in row) + " |" for vol, row in zip(GRID_VOLUMES, grid)]
        h, ramp = int(v["horizon_quarters"]), v["ramp_first_quarter"]
        thead = "| Share after waiting | " + " | ".join(f"net = {m:g}× break-even" for m in TIMING_MARGINS) + " |"
        trows = [thead, "|---|" + "---|" * len(TIMING_MARGINS)]
        trows += [f"| {pct(w)} of target | " + " | ".join(f"+{pct(g)}" for g in gains) + " |"
                  for w, gains in timing_table(h, ramp)]
        return "\n\n".join([
            f"**Rule 1: break-even net capture, in bps per dollar traded, at {pct(share)} of aggregator flow.** "
            "Fixed cost includes operations and the cost of the inventory held on-chain. Launch only if the desk's "
            "measured net capture is above the cell for its volume and cost.",
            "\n".join(rows),
            f"**Rule 2: how much a quarter of waiting must lift net capture to beat launching now** (over {h} quarters, "
            f"share ramping up in the launch quarter). The answer depends only on how far above break-even the AMM "
            f"runs and how much share a later launch can still win, not on volume or cost.",
            "\n".join(trows),
            "Read it as: if the AMM would earn twice its break-even and waiting costs a fifth of the share, waiting "
            f"only pays if testing improves net capture by {pct(dict(timing_table(h, ramp))[0.8][2])}. Small "
            "refinements are not worth a quarter.",
        ])

    def example(self) -> str:
        v = self.v
        result, be = evaluate(v), break_evens(v)
        h = int(v["horizon_quarters"])
        rows = ["| Option | " + " | ".join(f"Q{q}" for q in range(1, h + 1)) + " | Total |", "|" + "---|" * (h + 2)]
        for key, name in OPTIONS:
            r = result["options"][key]
            rows.append(f"| {name} | " + " | ".join(money(x) for x in r["quarters"]) + f" | **{money(r['total'])}** |")
        inputs = ["| Input | Value | Source |", "|---|---|---|"]
        inputs += [f"| {i.label} | {fmt_input(i)} | {_source(i)} |" for i in self.inputs]
        caveat = ("" if self.advises() else
                  f"{len(self.placeholders())} of {len(ECONOMIC_KEYS)} economic inputs are placeholders, so these "
                  "figures show how the options compare, not what the desk would earn. Do not read a recommendation "
                  "from them.")
        return "\n\n".join(filter(None, [
            "Every option uses the same inputs, horizon and baseline: the AMM's P&L on top of Coinbase quoting, "
            "which is identical in all three. " + caveat,
            "**AMM P&L per quarter while live** = daily volume × 91 days × share × net capture − fixed cost − "
            "inventory × cost of capital ÷ 4",
            "\n".join(inputs),
            "\n".join(rows),
            f"With these inputs the AMM needs {be['net_needed_bps']:.2f} bps net and gets {be['net_bps']:.2f} bps, so "
            + ("it makes money." if be["net_bps"] > be["net_needed_bps"] else
               "every AMM option loses money and waiting only looks better because it loses for one quarter fewer."),
        ]))

    def drivers(self) -> str:
        v = self.v
        stress = stress_tests(v, self.ev["assumptions"])
        rows = ["| Assumption | If it fails (illustrative) | Acts on | Net vs break-even (bps) |", "|---|---|---|---|"]
        for s in stress:
            if not s["stress"]:
                rows.append(f"| {s['id']}: {s['text']} | not in the model | | |")
                continue
            rows.append(f"| {s['id']}: {s['text']} | {s['stress']} | {s['acts_on']} | "
                        f"{s['net']:.2f} vs {s['breakeven']:.2f} |")
        return "\n\n".join([
            "Each row breaks one of the brief's assumptions in the worked example and shows what it moves: net "
            "capture (Rule 1's measured side), the break-even (through volume or share), or how long the AMM runs. "
            "The stress sizes are illustrative.",
            "\n".join(rows),
        ])

    def simulation(self) -> str:
        ev = self.ev
        acts = ", ".join(f"{n} {a.lower().replace('_', ' ')}" for a, n in ev["actions"].most_common())
        parts = [
            f"**What ran:** {ev['n_agents']} simulated agents over {len(ev['rounds'])} rounds in "
            f"{' and '.join(ev['worlds'])}, {ev['n_decisions']} decisions ({acts}). Each decision is in the audit "
            f"trail and anchored on Solana; the record ids below find it in MiroFish.",
            f"**Stance on \"{ev['question']}\":** {ev['tally']['for']} for, {ev['tally']['against']} against, "
            f"{ev['tally']['neutral']} neutral; mean {signed(ev['mean'])} (first half {signed(ev['early_mean'])}, "
            f"second half {signed(ev['late_mean'])}).",
        ]
        if not ev["graded"] or ev["flippers"]:
            parts.append(f"**How reliable that is:** the tags come from {', '.join(ev['tagger']) or 'the observer model'}"
                         + (", which only used −1, 0 and +1" if not ev["graded"] else "")
                         + (f"; {len(ev['flippers'])} agents were tagged both for and against" if ev["flippers"] else "")
                         + ". Treat it as tone, not a measurement of support.")
        cited = sorted((a for a in ev["assumption_rows"] if a["n"]), key=lambda a: -a["n"])[:3]
        if cited:
            parts.append("**Assumptions the agents leaned on most:** "
                         + "; ".join(f"{a['id']} {a['text'].rstrip('.')} ({a['n']} decisions)" for a in cited) + ".")
        if ev["top_influencers"]:
            parts.append("**Who drew the most reactions:** " + ", ".join(f"{n} ({c})" for n, c in ev["top_influencers"]) + ".")
        picks = pick_quotes(ev)
        if picks:
            parts.append("**Posts from the run.** Written by simulated agents named after roles and organisations in "
                         "the brief, not by the real companies or people.")
            parts += [quote_block(p) for p in picks]
        return "\n\n".join(parts)

    def limits(self) -> str:
        ev = self.ev
        checks = [
            ("Only one scenario was simulated",
             "The run played out the launch announcement. \"Wait a quarter\" and \"Coinbase only\" were never "
             "simulated, so agent reactions cannot compare the options."),
            ("The question has one side",
             f"Stance is measured against \"{ev['question']}\". \"Against\" does not say whether an agent prefers "
             "waiting or Coinbase only."),
            ("Approval is not evidence",
             "Nothing in the verdict or the rules uses agent sentiment. It is reported separately."),
        ]
        if ev["real_names"]:
            checks.append(("Agents play real organisations",
                           f"{', '.join(ev['real_names'])} are personas built from the brief. Their posts show how a "
                           "language model imagines them, not what they would do."))
        if ev["drift"]:
            d = ev["drift"][0]
            checks.append(("Some agents lost their persona",
                           f"{len(ev['drift'])} post{'s speak' if len(ev['drift']) != 1 else ' speaks'} as a different "
                           f"organisation (for example {d.get('agent')} writing \"{(d.get('content') or '')[:60]}…\")."))
        if ev["capture_errors"]:
            checks.append(("Some turns were rejected",
                           f"{ev['capture_errors']} agent turns produced no valid action and are excluded."))
        if self.model and not self.advises():
            checks.append(("The worked example uses placeholders",
                           f"{len(self.placeholders())} of {len(ECONOMIC_KEYS)} economic inputs are not in the brief. "
                           "The rules do not depend on them; the example does."))
        return "\n".join(f"- **{title}.** {body}" for title, body in checks)



# ═══════════════════════════════════════════════════════════════
# Simulated decision: any question that is not the market-making demo
# ═══════════════════════════════════════════════════════════════

OPTIONS_LINE = re.compile(r"^\s*options?\s*:\s*$", re.I | re.M)


def options_from_brief(brief: str) -> list[str]:
    """The brief's option list ("Options:" followed by "- ..." lines), if it has one."""
    if not brief:
        return []
    m = OPTIONS_LINE.search(brief)
    if not m:
        return []
    out = []
    for line in brief[m.end():].splitlines():
        if not line.strip():
            if out:
                break
            continue
        if line.lstrip().startswith(("-", "*")):
            out.append(line.lstrip(" -*").strip())
        else:
            break
    return out[:6]


def lean(s: float) -> str:
    return "for" if s > 0.15 else "against" if s < -0.15 else "undecided"


def _short(text: str, n: int = 110) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


@dataclass
class SimulatedDecision:
    """What the simulated cast decided, how it moved, who held and who moved, and why."""
    requirement: str
    ev: dict
    positions: dict = field(default_factory=dict)  # agent_id -> agent config (stance_score, wants, red_lines, would_change_if)
    brief: str = ""
    model: bool = False
    inputs: list = field(default_factory=list)

    def __post_init__(self):
        ev = self.ev
        self.names = dict(ev["names"])
        for d in ev.get("all_decisions", []):  # event posters may never have made a scored decision
            if d.get("agent") and d.get("agent_id") is not None:
                self.names.setdefault(d["agent_id"], d["agent"])
        self.scored = sorted(
            [d for d in ev["decisions"]
             if isinstance((d.get("annotation") or {}).get("stance"), (int, float)) and d.get("round") is not None],
            key=lambda d: (d["round"], d.get("timestamp") or ""))
        self.traj = defaultdict(list)
        for d in self.scored:
            self.traj[d["agent_id"]].append((d["round"], d["annotation"]["stance"], d))
        self.events = [d for d in ev.get("all_decisions", [])
                       if d.get("summary_source") == "system" and (d.get("round") or 0) >= 1 and d.get("content")]
        self.rounds = sorted({d["round"] for d in self.scored})
        self.decider = self._decider()
        self.options = options_from_brief(self.brief)

    # ---- who decides, where everyone started and ended -----------------
    def _decider(self):
        question = (self.ev.get("question") or "").lower()
        best = None
        for agent_id, name in self.names.items():
            plain = re.sub(r"\s*\(.*\)", "", name or "").strip().lower()
            if len(plain) < 3:
                continue
            at = question.find(plain)
            if at >= 0 and (best is None or at < best[0]):
                best = (at, agent_id)
        return best[1] if best else None

    def first_last(self) -> dict:
        return {a: (pts[0][1], pts[-1][1], len(pts)) for a, pts in self.traj.items() if pts}

    def _tally(self, index: int):
        vals = [v[index] for v in self.first_last().values()]
        return Counter(lean(s) for s in vals), (statistics.mean(vals) if vals else None)

    def overall(self) -> str:
        end, _ = self._tally(1)
        n = sum(end.values())
        if not n:
            return "undecided"
        if end["for"] > end["against"] and end["for"] * 2 >= n:
            return "for"
        if end["against"] > end["for"] and end["against"] * 2 >= n:
            return "against"
        return "split"

    def _round_mean(self, agent_id: int, round_no: int):
        vals = [s for r, s, _ in self.traj[agent_id] if r == round_no]
        return statistics.mean(vals) if vals else None

    def per_round(self) -> list[dict]:
        """Scored decisions, stance and position changes per round, with that round's events."""
        rows = []
        previous = {}
        for r in self.rounds:
            here = [d for d in self.scored if d["round"] == r]
            vals = [d["annotation"]["stance"] for d in here]
            moved = 0
            for agent_id in {d["agent_id"] for d in here}:
                now = self._round_mean(agent_id, r)
                before = previous.get(agent_id)
                if before is not None and now is not None and abs(now - before) >= 0.3:
                    moved += 1
                previous[agent_id] = now
            rows.append({"round": r, "n": len(here), "for": sum(1 for v in vals if v > 0.15),
                         "against": sum(1 for v in vals if v < -0.15), "mean": statistics.mean(vals),
                         "moved": moved, "events": [e for e in self.events if e.get("round") == r]})
        return rows

    def movers_and_holders(self):
        movers, holders = [], []
        for agent_id, (first, last, n) in self.first_last().items():
            delta = last - first
            if abs(delta) >= 0.3:
                movers.append((agent_id, first, last, n))
            elif n >= 2 and abs(delta) < 0.15:
                holders.append((agent_id, first, last, n))
        movers.sort(key=lambda m: -abs(m[2] - m[1]))
        holders.sort(key=lambda h: -h[3])
        return movers, holders

    def _biggest_step(self, agent_id: int):
        """The round where this agent's stance moved most, and what it saw just before."""
        pts = self.traj[agent_id]
        best, best_round, prev = 0.0, None, None
        for r in sorted({r for r, _, _ in pts}):
            now = self._round_mean(agent_id, r)
            if prev is not None and abs(now - prev) > abs(best):
                best, best_round = now - prev, r
            prev = now
        if best_round is None:
            return None
        event = next((e for e in self.events if e.get("round") in (best_round, best_round - 1)), None)
        if event:
            return best_round, best, f"after {self._name(event.get('agent_id'))} announced \"{_short(event['content'], 120)}\""
        reactions = self.ev["reactions"]
        others = [d for d in self.ev["decisions"] if d.get("round") in (best_round, best_round - 1)
                  and d.get("agent_id") != agent_id and d.get("content") and d.get("action") in QUOTE_ACTIONS]
        if others:
            top = max(others, key=lambda d: (len(reactions.get(d["event_id"], [])), d.get("round") or 0))
            return best_round, best, f"after {self._name(top.get('agent_id'))} wrote \"{_short(top['content'], 120)}\""
        return best_round, best, "with no event or post that round to account for it"

    def _name(self, agent_id):
        return self.names.get(agent_id) or f"agent {agent_id}"

    def _position(self, agent_id) -> dict:
        return self.positions.get(agent_id) or {}

    # ---- sections --------------------------------------------------------
    def sections(self) -> list[tuple[str, str]]:
        return [("Verdict", self.verdict()),
                ("How the decision moved", self.movement()),
                ("Who held and who moved", self.people()),
                ("Arguments that carried", self.arguments()),
                ("What would change the outcome", self.triggers()),
                ("Limits", self.limits())]

    def title(self) -> str:
        return f"Decision analysis: {self.ev.get('question') or 'the decision'}"

    def summary(self) -> str:
        fl = self.first_last()
        if not fl:
            return "The run produced no decisions that could be scored, so there is no simulated verdict."
        start, start_mean = self._tally(0)
        end, end_mean = self._tally(1)
        n = len(fl)
        how = {"for": "leans for", "against": "leans against", "split": "is split", "undecided": "is undecided"}[self.overall()]
        text = (f"The simulated cast {how}: {end['for']} of {n} agents end for and {end['against']} against "
                f"(from {start['for']} and {start['against']} at the start); the mean position went {start_mean:+.2f} → {end_mean:+.2f}.")
        if self.decider in fl:
            text += f" {self._name(self.decider)}, who decides, ends {lean(fl[self.decider][1])}."
        return text

    def verdict(self) -> str:
        fl = self.first_last()
        if not fl:
            return ("**No scored decisions.** The run produced no posts, comments or quotes the observer could tag, "
                    "so there is nothing to decide from. Check that the agents were active and that the observer model answered.")
        start, start_mean = self._tally(0)
        end, end_mean = self._tally(1)
        n = len(fl)
        how = {"for": "leans for", "against": "leans against", "split": "is split", "undecided": "is undecided"}[self.overall()]
        movers, holders = self.movers_and_holders()
        lines = [
            f"**The simulated cast {how} on the question.** {end['for']} of {n} agents end for, {end['against']} against "
            f"and {end['undecided']} undecided; they started {start['for']}, {start['against']} and {start['undecided']}. "
            f"The mean position moved from {start_mean:+.2f} to {end_mean:+.2f} over {len(self.rounds)} rounds.",
        ]
        if self.decider in fl:
            first, last, count = fl[self.decider]
            pos = self._position(self.decider)
            held = "held that line" if abs(last - first) < 0.15 else f"moved from {first:+.2f}"
            lines.append(f"**{self._name(self.decider)}, who decides, ends {lean(last)} ({last:+.2f})** and {held} across "
                         f"{count} scored decisions." + (f" Its position: {pos['wants']}" if pos.get("wants") else ""))
        lines.append(f"**Positions:** {len(holders)} of {n} agents held their position through the run and {len(movers)} changed "
                     f"it by 0.3 or more" + (f" ({', '.join(self._name(m[0]) for m in movers[:4])})." if movers else "."))
        if self.options:
            lines.append("**The brief's options:**\n" + "\n".join(f"- {chr(65 + i)}. {o.rstrip('.')}" for i, o in enumerate(self.options))
                         + "\n\nStance is measured for or against the proposal as asked; \"against\" includes agents who prefer an alternative or waiting.")
        lines.append(self._trust_line())
        return "\n\n".join(lines)

    def _trust_line(self) -> str:
        ev = self.ev
        tagger = ", ".join(ev["tagger"]) or "the observer model"
        parts = [f"{len(self.scored)} scored decisions over {len(self.rounds)} rounds, tagged by {tagger}"]
        if ev["flippers"]:
            parts.append(f"{len(ev['flippers'])} agents were tagged on both sides")
        if ev.get("refused"):
            parts.append(f"{ev['refused']} actions were refused as repeats or self-votes")
        return ("**How far to trust it:** " + "; ".join(parts) + ". One scenario, played by simulated agents: a rehearsal "
                "of how the cast might argue, not a forecast.")

    def movement(self) -> str:
        rows = self.per_round()
        if not rows:
            return "No scored decisions."
        table = ["| Round | Scored | For | Against | Mean | Changed position | Event |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            event = "; ".join(f"{self._name(e.get('agent_id'))}: \"{_short(e['content'], 90)}\"" for e in r["events"]) or ""
            table.append(f"| R{r['round']} | {r['n']} | {r['for']} | {r['against']} | {r['mean']:+.2f} | {r['moved'] or ''} | {event} |")
        parts = ["Each row is one round: how many decisions were scored, how they split, the mean stance, how many agents "
                 "moved by 0.3 or more against their previous round, and any scheduled event posted that round.",
                 "\n".join(table)]
        swings = [(rows[i]["mean"] - rows[i - 1]["mean"], rows[i]) for i in range(1, len(rows))]
        if swings:
            delta, row = max(swings, key=lambda x: abs(x[0]))
            cause = (f"after {self._name(row['events'][0].get('agent_id'))} announced \"{_short(row['events'][0]['content'], 120)}\""
                     if row["events"] else "with no scheduled event that round")
            parts.append(f"**Largest swing:** R{row['round']}, {delta:+.2f} on the mean, {cause}.")
        if self.events:
            effects = []
            for e in self.events:
                before = [r for r in rows if r["round"] < e["round"]]
                after = [r for r in rows if r["round"] >= e["round"]][:2]
                if before and after:
                    effects.append(f"R{e['round']} {self._name(e.get('agent_id'))}: \"{_short(e['content'], 100)}\" → "
                                   f"mean {before[-1]['mean']:+.2f} → {statistics.mean(r['mean'] for r in after):+.2f}")
            if effects:
                parts.append("**Events and what followed:**\n" + "\n".join(f"- {x}" for x in effects))
        else:
            parts.append("No scheduled events were posted during this run, so every move came from the agents' own exchanges.")
        return "\n\n".join(parts)

    def people(self) -> str:
        movers, holders = self.movers_and_holders()
        parts = []
        if movers:
            lines = []
            for agent_id, first, last, n in movers[:6]:
                pos = self._position(agent_id)
                step = self._biggest_step(agent_id)
                line = f"- **{self._name(agent_id)}**: {first:+.2f} → {last:+.2f} over {n} decisions"
                if step:
                    line += f"; the biggest step came in R{step[0]} ({step[1]:+.2f}) {step[2]}"
                if pos.get("would_change_if"):
                    line += f". Its stated condition for changing: {pos['would_change_if']}"
                lines.append(line + ".")
            parts.append("**Moved:**\n" + "\n".join(lines))
        if holders:
            lines = []
            for agent_id, first, last, n in holders[:8]:
                pos = self._position(agent_id)
                line = f"- **{self._name(agent_id)}** held {lean(last)} ({last:+.2f}) across {n} decisions"
                if pos.get("wants"):
                    line += f": {pos['wants']}"
                lines.append(line.rstrip(".") + ".")
            parts.append("**Held:**\n" + "\n".join(lines))
        single = [a for a, (f_, l_, n) in self.first_last().items() if n == 1]
        if single:
            parts.append(f"{len(single)} agents spoke once, so they have no trajectory: "
                         + ", ".join(self._name(a) for a in single[:8]) + ("…" if len(single) > 8 else "") + ".")
        return "\n\n".join(parts) or "No agent has more than one scored decision."

    def arguments(self) -> str:
        ev = self.ev
        parts = []
        picks = pick_quotes(ev)
        if picks:
            parts.append("Verbatim posts, with the record that anchors each on Solana. Written by simulated agents named "
                         "after roles and organisations in the brief, not by the real companies or people.")
            parts += [quote_block(p) for p in picks]
        rows = sorted((a for a in ev["assumption_rows"] if a["n"]), key=lambda a: -a["n"])
        if rows:
            table = ["| Assumption | Cited | Cited mostly by |", "|---|---|---|"]
            for a in rows[:8]:
                side = "for" if a["mean"] is not None and a["mean"] > 0.15 else "against" if a["mean"] is not None and a["mean"] < -0.15 else "both sides"
                table.append(f"| {a['id']} {_short(a['text'], 90)} | {a['n']} | {side} ({a['mean']:+.2f}) |")
            parts.append("**Assumptions the arguments rested on:**\n\n" + "\n".join(table))
        if ev["top_influencers"]:
            parts.append("**Who drew the most reactions:** " + ", ".join(f"{n} ({c})" for n, c in ev["top_influencers"]) + ".")
        return "\n\n".join(parts) or "No posts with text to quote."

    def triggers(self) -> str:
        fl = self.first_last()
        parts = []
        by_side = defaultdict(list)
        for agent_id, (first, last, n) in fl.items():
            cond = self._position(agent_id).get("would_change_if")
            if cond:
                by_side[lean(last)].append((self._name(agent_id), cond))
        for side in ("against", "for", "undecided"):
            if by_side.get(side):
                parts.append(f"**What would move the agents now {side}:**\n"
                             + "\n".join(f"- {name}: {cond.rstrip('.')}." for name, cond in by_side[side][:6]))
        rows = [a for a in self.ev["assumption_rows"] if a["n"] and a["mean"] is not None]
        if rows:
            against = [a for a in rows if a["mean"] < -0.15]
            for_ = [a for a in rows if a["mean"] > 0.15]
            if against:
                parts.append("**Assumptions the case against rests on** (if they held, the against side would weaken): "
                             + "; ".join(f"{a['id']} {_short(a['text'], 80)}" for a in against[:4]) + ".")
            if for_:
                parts.append("**Assumptions the case for rests on** (if they failed, support would fall): "
                             + "; ".join(f"{a['id']} {_short(a['text'], 80)}" for a in for_[:4]) + ".")
        if not parts:
            parts.append("The agents stated no conditions and cited no assumptions, so the run gives no triggers. "
                         "Give the cast positions (wants, red lines, what would change their mind) and run again.")
        return "\n\n".join(parts)

    def limits(self) -> str:
        ev = self.ev
        checks = [
            ("One scenario", "The run played the brief's announcement and the scheduled events. The alternatives were not run "
                             "side by side, so this shows how the cast argues about the proposal, not which option is best."),
            ("Stance is a model's reading", f"Each decision's for/against tag comes from {', '.join(ev['tagger']) or 'the observer model'}, "
                                           "reading the agent's stated reasons. Likes, reposts and follows are not scored."),
        ]
        if ev["real_names"]:
            checks.append(("Agents play real organisations",
                           f"{', '.join(ev['real_names'])} are personas built from the brief. Their posts show how a language "
                           "model imagines them, not what they would do."))
        if ev["drift"]:
            d = ev["drift"][0]
            checks.append(("Some agents lost their persona",
                           f"{len(ev['drift'])} post{'s speak' if len(ev['drift']) != 1 else ' speaks'} as a different organisation "
                           f"(for example {d.get('agent')} writing \"{(d.get('content') or '')[:60]}…\")."))
        if ev.get("refused"):
            checks.append(("Refused actions", f"{ev['refused']} actions were refused as repeats or self-votes and never ran; "
                                              "they are on chain as failed outcomes."))
        if ev["capture_errors"]:
            checks.append(("Rejected turns", f"{ev['capture_errors']} agent turns produced no valid action and are excluded."))
        return "\n".join(f"- **{title}.** {body}" for title, body in checks)

def build(requirement: str, view: dict, brief: str = "", llm=None,
          log: Callable[[str], None] = lambda m: None, agent_configs=None):
    """The market-making demo gets its economic model; every other question gets the simulated decision."""
    ev = evidence(view, brief)
    if is_market_making(requirement, brief):
        return DecisionAnalysis(requirement=requirement, inputs=inputs_from_brief(brief, llm=llm, log=log), ev=ev, model=True)
    positions = {}
    for cfg in agent_configs or []:
        try:
            positions[int(cfg.get("agent_id"))] = cfg
        except (TypeError, ValueError):
            continue
    return SimulatedDecision(requirement=requirement, ev=ev, positions=positions, brief=brief)


# ═══════════════════════════════════════════════════════════════
# Clean-up for free-form report sections
# ═══════════════════════════════════════════════════════════════

TOOL_LEAK = re.compile(r"```(?:json)?\s*\{\s*\"name\"\s*:.*?```|<tool_call>.*?</tool_call>", re.S)
QUOTE_LINE = re.compile(r"^\s*>\s*(.+)$")
INNER_QUOTE = re.compile(r"[\"“]([^\"”]{12,})[\"”]")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def quote_found(quote: str, corpus: list[str]) -> bool:
    """A quote counts as found when its words appear in order in one source text (allowing light edits)."""
    q = _words(quote)
    if len(q) < 3:
        return True
    needle = " ".join(q)
    for text in corpus:
        hay = " ".join(_words(text))
        if needle in hay:
            return True
        hay_words = set(hay.split())
        if len(q) >= 8 and sum(w in hay_words for w in q) / len(q) >= 0.9 and " ".join(q[:4]) in hay:
            return True
    return False


def sanitize_section(content: str, corpus: list[str]) -> tuple[str, int]:
    """Drop leaked tool calls and quotes that are not in the simulation record; use MiroFish world names."""
    content = TOOL_LEAK.sub("", content or "")
    kept, removed = [], 0
    for line in content.split("\n"):
        m = QUOTE_LINE.match(line)
        inner = INNER_QUOTE.findall(m.group(1)) if m else []
        if m and inner and not all(quote_found(q, corpus) for q in inner):
            removed += 1
            continue
        kept.append(line)
    text = "\n".join(kept)
    text = re.sub(r"\bTwitter\b", "Info Plaza", text)
    text = re.sub(r"\bReddit\b", "Topic Community", text)
    if removed:
        text += f"\n\n*{removed} quote{'s' if removed != 1 else ''} removed: not found in the simulation record.*"
    return text, removed
