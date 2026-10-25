"""The decision report for any question: where the cast started and ended, how it moved, who held, and why."""

from app.services import decision_report as dr


def decision(event_id, agent_id, agent, round_no, stance, content="A view with enough words to quote here.",
             action="CREATE_POST", source="model", assumptions=()):
    return {"event_id": event_id, "agent_id": agent_id, "agent": agent, "round": round_no, "platform": "twitter",
            "action": action, "content": content, "summary_source": source, "timestamp": f"2026-10-25T06:{round_no:02d}:00",
            "annotation": None if source != "model" else {"stance": stance, "assumptions": list(assumptions), "model": "gemini:x"},
            "outcome": {"success": True}}


def view():
    return {
        "question": "Should the UK Government fund a bounded pilot for transportable microreactors?",
        "assumptions": [{"id": "A1", "text": "Microreactors can meet UK safety requirements."},
                        {"id": "A2", "text": "Private capital will fund the pilot."}],
        "decisions": [
            decision("d1", 1, "UK Government", 1, 0.6, assumptions=("A1",)),
            decision("d2", 2, "Office for Nuclear Regulation", 1, -0.5, assumptions=("A1",)),
            decision("d3", 3, "Centrica", 1, 0.5, assumptions=("A1",)),
            decision("e1", 9, "HM Treasury", 2, None, content="Treasury rules out grant funding for any pilot.", source="system"),
            decision("d4", 1, "UK Government", 3, 0.5, assumptions=("A1",)),
            decision("d5", 2, "Office for Nuclear Regulation", 3, -0.6, assumptions=("A1",)),
            decision("d6", 3, "Centrica", 3, -0.4, assumptions=("A2",)),
            {**decision("d7", 3, "Centrica", 3, None, action="LIKE_POST", content=None), "annotation": None,
             "outcome": {"success": False, "error": "That is your own post; you cannot like, vote on or repost it."}},
        ],
        "influence": {"edges": [{"source": 1, "target": 3, "count": 2}], "reactions": {"d1": ["d3", "d6"]}},
        "capture_errors": [],
    }


BRIEF = "## The decision\n\nShould the UK fund a pilot?\n\nOptions:\n\n- Fund a pilot\n- Wait for the technology to mature\n\n## Background\n"
CONFIGS = [{"agent_id": 3, "stance_score": 0.6, "wants": "A funded pilot by 2028.", "would_change_if": "The Treasury refuses any support."},
           {"agent_id": 1, "stance_score": 0.7, "wants": "A decision this parliament."}]


def test_report_is_about_the_simulated_decision_not_the_amm_demo():
    rep = dr.build("Simulate how regulators react to a microreactor pilot", view(), BRIEF, agent_configs=CONFIGS)
    assert isinstance(rep, dr.SimulatedDecision) and rep.model is False
    text = "\n".join(body for _, body in rep.sections()) + rep.summary()
    for leak in ("Coinbase", "quarter", "launching", "fees, defence or routing", "No recommendation", "economic model"):
        assert leak not in text, leak
    assert [t for t, _ in rep.sections()] == ["Verdict", "How the decision moved", "Who held and who moved",
                                               "Arguments that carried", "What would change the outcome", "Limits"]


def test_verdict_reads_start_end_and_the_decider():
    rep = dr.build("x", view(), BRIEF, agent_configs=CONFIGS)
    assert rep.decider == 1  # "UK Government" appears first in the question
    v = rep.verdict()
    assert "leans against" in v and "1 of 3 agents end for, 2 against" in v
    assert "they started 2, 1 and 0" in v
    assert "UK Government, who decides, ends for (+0.50)" in v and "held that line" in v
    assert "- A. Fund a pilot\n- B. Wait for the technology to mature" in v
    assert "1 actions were refused" in v


def test_movement_table_shows_the_event_and_the_swing():
    rep = dr.build("x", view(), BRIEF, agent_configs=CONFIGS)
    m = rep.movement()
    assert "| R1 | 3 | 2 | 1 | +0.20 |" in m
    assert "| R3 | 3 | 1 | 2 | -0.17 | 1 |" in m
    assert "Largest swing:** R3" in m
    assert "HM Treasury" in m and "Treasury rules out grant funding" in m and "mean +0.20 →" in m


def test_movers_cite_their_condition_and_what_they_saw():
    rep = dr.build("x", view(), BRIEF, agent_configs=CONFIGS)
    p = rep.people()
    assert "**Centrica**: +0.50 → -0.40" in p and "biggest step came in R3 (-0.90) after HM Treasury announced" in p
    assert "Its stated condition for changing: The Treasury refuses any support." in p
    assert "**UK Government** held for (+0.50)" in p and "A decision this parliament" in p
    assert "**Office for Nuclear Regulation** held against" in p


def test_triggers_group_conditions_by_current_side():
    rep = dr.build("x", view(), BRIEF, agent_configs=CONFIGS)
    t = rep.triggers()
    assert "**What would move the agents now against:**\n- Centrica: The Treasury refuses any support." in t
    assert "Assumptions the case against rests on" in t and "A2" in t and "Assumptions the case for" not in t
    assert rep.summary().startswith("The simulated cast leans against: 1 of 3 agents end for and 2 against (from 2 and 1 at the start)")
    assert rep.summary().endswith("UK Government, who decides, ends for.")


def test_options_parse_and_market_making_still_gets_its_model():
    assert dr.options_from_brief(BRIEF) == ["Fund a pilot", "Wait for the technology to mature"]
    assert dr.options_from_brief("no options here") == []
    rep = dr.build("Should the desk launch a SOL-USDC AMM?", view(), "The desk wants 10% of aggregator flow.")
    assert isinstance(rep, dr.DecisionAnalysis) and rep.model is True
