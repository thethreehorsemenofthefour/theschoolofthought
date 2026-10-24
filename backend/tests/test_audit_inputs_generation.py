from app.services.simulation_config_generator import SimulationParameters, normalize_audit_inputs


def test_audit_inputs_are_validated_and_capped():
    raw = {"question": "  Should the Desk launch?  ",
           "assumptions": [{"id": "A1", "text": "Volume holds"}, {"id": "A1", "text": "duplicate"},
                           {"id": "", "text": "no id"}, {"id": "A2", "text": ""}, "junk",
                           *({"id": f"B{i}", "text": "x"} for i in range(20))]}
    question, assumptions = normalize_audit_inputs(raw)
    assert question == "Should the Desk launch?"
    assert assumptions[0] == {"id": "A1", "text": "Volume holds"} and len(assumptions) == 12
    assert normalize_audit_inputs("not json") == (None, [])


def test_config_only_carries_audit_inputs_when_present():
    base = dict(simulation_id="s", project_id="p", graph_id="g", simulation_requirement="r")
    assert "audit_question" not in SimulationParameters(**base).to_dict()
    data = SimulationParameters(**base, audit_question="Q?", audit_assumptions=[{"id": "A1", "text": "t"}]).to_dict()
    assert data["audit_question"] == "Q?" and data["audit_assumptions"] == [{"id": "A1", "text": "t"}]
