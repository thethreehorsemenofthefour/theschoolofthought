"""Decision analysis report: rules, quote-checked inputs, labelled evidence, no invented quotes."""

import os

import pytest

from app.services import decision_report as dr

BRIEF = """# Market brief
A trading desk is deciding whether to launch a prop AMM for SOL-USDC, keep quoting on Coinbase only, or wait.
- HumidiFi was the largest prop AMM through 2025. BisonFi overtook it in January 2026.
## Key assumptions to test
- A1: On-chain SOL-USDC volume stays near today's level.
- A2: Incumbent prop AMMs don't cut fees in response.
## The announcement
The Desk announces it will begin quoting SOL-USDC through its own prop AMM, aiming to win 10% of aggregator flow within a quarter.
"""


def decision(eid, agent_id, agent, stance, content, rnd=1, action="CREATE_POST", platform="reddit", assumptions=("A1",)):
    return {"event_id": eid * 8, "agent_id": agent_id, "agent": agent, "platform": platform, "round": rnd, "action": action,
            "summary_source": "model", "content": content,
            "annotation": {"stance": stance, "assumptions": list(assumptions), "model": "llama3.2:1b"}}


def view():
    return {
        "question": "Should the Desk launch a SOL-USDC prop AMM on Solana this quarter?",
        "assumptions": [{"id": "A1", "text": "On-chain SOL-USDC volume stays near today's level."},
                        {"id": "A2", "text": "Incumbent prop AMMs don't cut fees in response."}],
        "decisions": [
            decision("a", 0, "HumidiFi", 1.0, "We welcome the new entrant and will compete on quote quality every slot."),
            decision("b", 0, "HumidiFi", -1.0, "We will defend our SOL-USDC flow and may cut fees if routing shifts.", rnd=2),
            decision("c", 1, "Coinbase", 1.0, "At the Desk, we focus on accurate reference prices for SOL-USD markets.",
                     platform="twitter"),
            decision("d", 2, "CEX-DEX arbitrageurs", 0.0, "Stale quotes on any venue are an opportunity for us to trade.",
                     rnd=2, assumptions=("A2",)),
            decision("e", 3, "the Desk", 1.0, "Launching our prop AMM this quarter to win aggregator flow on Solana."),
        ],
        "influence": {"edges": [{"source": 3, "target": 0, "count": 2, "weight": 4}], "reactions": {"e" * 8: ["b" * 8]}},
        "capture_errors": [{"reason": "Model turn returned no tool call"}],
    }


# ---------- the model and its rules ----------

def test_timing_rule_matches_the_model_exactly():
    v = dr.values(dr.DEFAULT_INPUTS)
    v.update(gross_capture_bps=3.0, adverse_selection_bps=0.6)
    be = dr.break_evens(v)
    gain = be["gain_to_match_bps"]
    tied = dict(v, wait_capture_gain_bps=gain)
    assert sum(dr.quarter_pnl(tied, "wait")) == pytest.approx(sum(dr.quarter_pnl(tied, "launch_now")), rel=1e-9)


def test_timing_table_is_scale_free_and_grows_with_share_loss():
    table = dict(dr.timing_table())
    assert table[1.0][2] == pytest.approx(0.2)  # 2x break-even, no share loss: +20% net capture
    assert table[0.8][2] == pytest.approx(0.5)
    assert all(a < b < c for a, b, c in zip(table[1.0], table[0.8], table[0.6]))


def test_breakeven_grid_halves_with_double_volume():
    grid = dr.breakeven_grid(0.10)
    assert grid[2][1] == pytest.approx(grid[1][1] / 2)
    assert grid[1][1] == pytest.approx(1e6 / (1e9 * 91 * 0.10) * 1e4)


def test_options_share_inputs_and_coinbase_is_the_zero_baseline():
    result = dr.evaluate(dr.values(dr.DEFAULT_INPUTS))
    assert result["options"]["coinbase_only"]["total"] == 0
    assert result["options"]["wait"]["quarters"][0] == 0  # nothing earned or spent before a later launch


# ---------- inputs from the brief ----------

def test_brief_numbers_need_a_matching_quote():
    share = next(i for i in dr.DEFAULT_INPUTS if i.key == "target_share")
    ok = dr.checked_input(share, 10, "aiming to win 10% of aggregator flow within a quarter", BRIEF)
    assert ok.value == pytest.approx(0.10) and ok.source == "brief"
    assert dr.checked_input(share, 0.25, "aiming to win 10% of aggregator flow", BRIEF) is None  # number not stated
    assert dr.checked_input(share, 0.10, "aiming to win 10% of all DEX volume", BRIEF) is None  # quote not in brief


class FakeLLM:
    def __init__(self, answer):
        self.answer = answer

    def chat_json(self, **kwargs):
        return self.answer


def test_model_guesses_are_dropped_and_the_share_is_read_from_the_brief():
    llm = FakeLLM({"inputs": [{"key": "daily_volume_usd", "value": 2e9, "quote": "volume is about $2B a day"},
                              {"key": "gross_capture_bps", "value": 1.5, "quote": "BisonFi overtook it"}]})
    inputs = {i.key: i for i in dr.inputs_from_brief(BRIEF, llm=llm)}
    assert inputs["daily_volume_usd"].source == "placeholder" and inputs["gross_capture_bps"].source == "placeholder"
    assert inputs["target_share"].source == "brief" and inputs["target_share"].value == pytest.approx(0.10)


# ---------- the report ----------

def test_no_recommendation_from_placeholders():
    analysis = dr.build("Should the desk launch a prop AMM, quote on Coinbase only or wait?", view(), BRIEF)
    assert analysis.model and not analysis.advises()
    text = "\n".join(body for _, body in analysis.sections())
    assert "No go/no-go from this brief" in text and "Recommendation:" not in text
    assert "Coinbase quoting is not the alternative" in text
    assert "placeholder" in analysis.example()


def test_recommendation_only_when_the_brief_has_the_economics():
    analysis = dr.build("prop AMM launch", view(), BRIEF)
    analysis.inputs = [dr.replace(i, source="brief", quote="q") if i.key in dr.ECONOMIC_KEYS else i for i in analysis.inputs]
    assert analysis.advises() and analysis.verdict().startswith("**Recommendation:")


def test_evidence_is_labelled_verbatim_and_checks_personas():
    analysis = dr.build("prop AMM launch", view(), BRIEF)
    ev = analysis.ev
    assert ev["tally"] == {"for": 3, "against": 1, "neutral": 1}
    assert ev["flippers"] == ["HumidiFi"]
    assert "HumidiFi" in ev["real_names"] and "CEX-DEX arbitrageurs" not in ev["real_names"]
    assert [d["agent"] for d in ev["drift"]] == ["Coinbase"]  # Coinbase writing as the Desk
    sim = analysis.simulation()
    for pick in dr.pick_quotes(ev):
        assert pick["decision"]["content"] in sim
    assert "not by the real companies or people" in sim
    assert "Twitter" not in sim and "Reddit" not in sim
    limits = analysis.limits()
    assert "Only one scenario was simulated" in limits and "Approval is not evidence" in limits


def test_non_market_making_decisions_get_no_financial_model():
    analysis = dr.build("Should the city ban cars downtown?", view(), "A city council brief about traffic.")
    assert not analysis.model
    assert [t for t, _ in analysis.sections()] == ["Verdict", "How the decision moved", "Who held and who moved",
                                                   "Arguments that carried", "What would change the outcome", "Limits"]


# ---------- clean-up for free-form sections ----------

def test_sanitize_removes_invented_quotes_and_leaked_tool_calls():
    corpus = ["We will defend our SOL-USDC flow and may cut fees if routing shifts."]
    section = "\n".join([
        "Traders on Reddit reacted.",
        '> "We will defend our SOL-USDC flow and may cut fees if routing shifts."',
        "> \"Investors on Twitter noted: 'Staying with Coinbase ensures we don't need to make any changes now.'\"",
        '```json\n{"name": "quick_search", "parameters": {"query": "x"}}\n```',
    ])
    text, removed = dr.sanitize_section(section, corpus)
    assert removed == 1 and "Staying with Coinbase" not in text and "quick_search" not in text
    assert "defend our SOL-USDC flow" in text and "Topic Community" in text and "Reddit" not in text
    assert "1 quote removed" in text


# ---------- the report agent writes it through the normal files ----------

def test_report_agent_writes_the_decision_analysis(tmp_path, monkeypatch):
    from app.services import report_agent as ra

    # The report folder and the two loggers (which build paths from UPLOAD_FOLDER) all go to tmp
    monkeypatch.setattr(ra.ReportManager, "REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setattr(ra.Config, "UPLOAD_FOLDER", str(tmp_path))
    agent = ra.ReportAgent(graph_id="g", simulation_id="sim_x", simulation_requirement="prop AMM launch",
                           llm_client=FakeLLM({"inputs": []}), zep_tools=object())
    analysis = dr.build("prop AMM launch", view(), BRIEF)
    monkeypatch.setattr(agent, "_decision_analysis", lambda: analysis)
    report = agent.generate_report(report_id="report_test")
    assert report.status == ra.ReportStatus.COMPLETED, report.error
    files = sorted(os.listdir(tmp_path / "reports" / "report_test"))
    assert "full_report.md" in files and "section_01.md" in files
    full = (tmp_path / "reports" / "report_test" / "full_report.md").read_text(encoding="utf-8")
    assert full.startswith("# Decision analysis:") and "## Decision rules" in full and "| Daily volume |" in full
