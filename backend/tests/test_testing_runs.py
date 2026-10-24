import asyncio
import json
import threading
from types import SimpleNamespace

import pytest
from mirofish_audit import testing_runs
from mirofish_audit.records import CaptureError, graph_edges
from mirofish_audit.store import AuditStore

SUMMARY = {
    "decision_summary": "Use the supplied information to complete the task",
    "selection_reasons": ["This addresses the original input"],
    "salient_observations": ["The input is available without domain conversion"],
}
SETTINGS = {
    "provider": "local",
    "llm_base_url": "http://127.0.0.1:11434/v1",
    "orchestrator_model": "planner-model",
    "swarm_model": "worker-model",
}


def options(**values):
    return {
        "context": {"task": "Compare arbitrary approaches", "inputs": [False, 0, None]},
        **values,
    }


class Model:
    def __init__(self, members=3, rounds=2):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))
        self.requests = []
        self.closed = False
        self.plan = {
            **SUMMARY,
            "members": [
                {
                    "name": f"Specialist {index}",
                    "persona": f"Investigate aspect {index}",
                    "context": {"focus": index},
                }
                for index in range(members)
            ],
            "rounds": rounds,
        }
        self.fail_action = None
        self.outputs = None
        self.before_response = None

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        data = json.loads(kwargs["messages"][-1]["content"])
        action = data.get("task")
        if self.before_response:
            await self.before_response(data)
        if action == self.fail_action:
            content = "invalid JSON"
        elif action == "SPAWN_SWARM":
            content = json.dumps(self.plan)
        elif action == "SYNTHESIZE":
            content = json.dumps(
                {
                    **SUMMARY,
                    "output": {
                        "answer": "Combined result",
                        "outputs": len(data["input_context"]["prior_outputs"]),
                    },
                }
            )
        else:
            output = (
                self.outputs[data["agent_id"]]
                if self.outputs is not None
                else {
                    "input": data["input_context"]["context"],
                    "member": data["name"],
                    "step": data["step"],
                }
            )
            content = json.dumps(
                {
                    **SUMMARY,
                    "output": output,
                    "action": "CUSTOM_TRANSFORM",
                    "action_args": {"nested": [1, 2]},
                }
            )
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )

    async def close(self):
        self.closed = True


@pytest.fixture
def engine(network, monkeypatch, tmp_path):
    chain, client, _store, _run = network
    model = Model()
    monkeypatch.setattr(testing_runs, "SolanaClient", lambda _config: client)
    monkeypatch.setattr(
        testing_runs, "create_model_client", lambda _settings: model, raising=False
    )
    return chain, client, tmp_path / "orchestrated-run", model


@pytest.mark.asyncio
async def test_orchestrator_spawns_members_uses_role_models_and_synthesizes_verified_result(
    engine,
):
    chain, client, directory, model = engine
    updates = []
    result = await testing_runs.run_test(
        directory, options(), SETTINGS, updates.append, threading.Event()
    )
    assert result["status"] == "completed" and result["pending_records"] == 0
    assert result["model_calls"] == len(model.requests) == 8
    assert [request["model"] for request in model.requests] == [
        "planner-model",
        *(["worker-model"] * 6),
        "planner-model",
    ]
    store = AuditStore(directory / "audit/audit.sqlite3")
    records = list(store.iterate(result["run_id"]))
    start = next(record for record in records if record["kind"] == "run_start")
    assert (
        start["agents"][0]["agent_id"] == -1
        and start["agents"][0]["role"] == "orchestrator"
    )
    assert start["context"] == options()["context"]
    assert start["orchestrator_model"] == SETTINGS["orchestrator_model"]
    assert start["swarm_model"] == SETTINGS["swarm_model"]
    spawn = next(record for record in records if record["kind"] == "swarm_spawn")
    assert [member["name"] for member in spawn["agents"]] == [
        member["name"] for member in model.plan["members"]
    ]
    assert [member["agent_id"] for member in spawn["agents"]] == [0, 1, 2]
    assert len({member["entity_uuid"] for member in spawn["agents"]}) == 3
    decisions = [record for record in records if record["kind"] == "decision"]
    assert len(decisions) == 8 and all(
        record["summary_source"] == "model" for record in decisions
    )
    planner, final = decisions[0], decisions[-1]
    assert planner["action"] == "SPAWN_SWARM" and final["action"] == "SYNTHESIZE"
    assert spawn["decision_id"] == planner["event_id"]
    members = [record for record in decisions if record["agent_id"] != -1]
    assert final["context_parent_ids"] == [record["event_id"] for record in members]
    assert final["output"] == {"answer": "Combined result", "outputs": 6}
    for record in members:
        assert record["input_context"]["context"] == options()["context"]
        assert (
            len(record["input_context"]["prior_outputs"])
            == (record["round_num"] - 1) * 3
        )
        assert record["context_parent_ids"] == [
            row["event_id"] for row in record["input_context"]["prior_outputs"]
        ]
    scenario = json.loads((directory / "scenario.json").read_text())
    assert scenario["members"] == spawn["agents"] and scenario["rounds"] == 2
    assert json.loads((directory / "profiles.json").read_text()) == spawn["agents"]
    outputs = json.loads((directory / "outputs.json").read_text())
    assert len(outputs["outputs"]) == 6 and outputs["final_output"] == final["output"]
    assert outputs["final_decision_id"] == final["event_id"]
    assert result["final_output"] == final["output"]
    assert {
        edge["target"] for edge in graph_edges(spawn) if edge["type"] == "spawned"
    } == {f"agent:{result['run_id']}:swarm:{index}" for index in range(3)}
    assert chain.transactions and model.closed
    assert updates[-1]["model_calls"] == 8
    store.close()
    await client.http.aclose()


@pytest.mark.asyncio
async def test_spawn_is_finalized_before_any_member_is_called(engine, monkeypatch):
    _chain, client, directory, model = engine
    entered, release = asyncio.Event(), asyncio.Event()
    flush = testing_runs.MemoPublisher.flush
    checkpoints = 0

    async def held(self, stop):
        nonlocal checkpoints
        checkpoints += 1
        if checkpoints == 1:
            entered.set()
            await release.wait()
        await flush(self, stop)

    monkeypatch.setattr(testing_runs.MemoPublisher, "flush", held)
    task = asyncio.create_task(
        testing_runs.run_test(
            directory, options(), SETTINGS, lambda _: None, threading.Event()
        )
    )
    await asyncio.wait_for(entered.wait(), 1)
    assert len(model.requests) == 1
    assert (
        json.loads(model.requests[0]["messages"][-1]["content"])["task"]
        == "SPAWN_SWARM"
    )
    release.set()
    result = await asyncio.wait_for(task, 2)
    assert result["status"] == "completed" and checkpoints == 4
    await client.http.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "phase,expected_requests",
    [("SPAWN_SWARM", 1), ("MEMBER_DECISION", 4), ("SYNTHESIZE", 8)],
)
async def test_invalid_model_result_is_anchored_and_no_later_phase_runs(
    engine, phase, expected_requests
):
    _chain, client, directory, model = engine
    model.fail_action = phase
    with pytest.raises(CaptureError):
        await testing_runs.run_test(
            directory, options(), SETTINGS, lambda _: None, threading.Event()
        )
    assert len(model.requests) == expected_requests
    store = AuditStore(directory / "audit/audit.sqlite3")
    run = store.run()
    assert run["status"] == "capture_failed"
    records = list(store.iterate(run["run_id"]))
    assert any(record["kind"] == "capture_error" for record in records)
    assert store.status(run["run_id"])["pending_records"] == 0
    if phase == "SPAWN_SWARM":
        assert not [
            record
            for record in records
            if record["kind"] in ("swarm_spawn", "decision")
        ]
    if phase != "SYNTHESIZE":
        assert not [
            record for record in records if record.get("action") == "SYNTHESIZE"
        ]
    assert model.closed
    store.close()
    await client.http.aclose()


@pytest.mark.asyncio
async def test_stop_interrupts_planning_publication_and_keeps_outbox(
    engine, monkeypatch
):
    _chain, client, directory, model = engine
    entered = asyncio.Event()

    async def blocked(self, stop):
        entered.set()
        await stop.wait()
        raise asyncio.CancelledError

    monkeypatch.setattr(testing_runs.MemoPublisher, "flush", blocked)
    stop = threading.Event()
    task = asyncio.create_task(
        testing_runs.run_test(directory, options(), SETTINGS, lambda _: None, stop)
    )
    await asyncio.wait_for(entered.wait(), 1)
    stop.set()
    result = await asyncio.wait_for(task, 1)
    assert result["status"] == "stopped" and result["pending_records"] > 0
    assert len(model.requests) == 1 and model.closed
    assert (directory / "scenario.json").exists()
    await client.http.aclose()


@pytest.mark.asyncio
async def test_stop_cancels_pending_model_request(engine):
    _chain, client, directory, model = engine
    entered, cancelled = asyncio.Event(), asyncio.Event()

    async def blocked(_data):
        entered.set()
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    model.before_response = blocked
    stop = threading.Event()
    task = asyncio.create_task(
        testing_runs.run_test(directory, options(), SETTINGS, lambda _: None, stop)
    )
    await asyncio.wait_for(entered.wait(), 1)
    stop.set()
    result = await asyncio.wait_for(task, 1)
    assert result["status"] == "stopped" and cancelled.is_set() and model.closed
    await client.http.aclose()


@pytest.mark.asyncio
async def test_provider_errors_never_echo_api_key_into_artifacts(engine):
    _chain, client, directory, model = engine
    secret = "provider-echo-secret-that-must-stay-private"

    class AuthenticationFailure(RuntimeError):
        status_code = 401

    async def reject(_data):
        raise AuthenticationFailure(secret)

    model.before_response = reject
    with pytest.raises(CaptureError, match="authentication failed") as failure:
        await testing_runs.run_test(
            directory,
            options(),
            {**SETTINGS, "llm_api_key": secret},
            lambda _: None,
            threading.Event(),
        )
    assert secret not in str(failure.value)
    for file in directory.rglob("*"):
        if file.is_file():
            assert secret.encode() not in file.read_bytes()
    await client.http.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "context",
    [None, False, 0, "arbitrary instructions", [1, None], {"values": [False, 0]}],
)
async def test_arbitrary_context_survives_orchestration_and_member_outputs(
    engine, context
):
    _chain, client, directory, model = engine
    model.plan.update(
        members=[{"name": "Worker", "persona": "", "context": context}], rounds=1
    )
    result = await testing_runs.run_test(
        directory, options(context=context), SETTINGS, lambda _: None, threading.Event()
    )
    store = AuditStore(directory / "audit/audit.sqlite3")
    member = next(
        record
        for record in store.iterate(result["run_id"])
        if record["kind"] == "decision" and record["agent_id"] == 0
    )
    assert json.dumps(member["input_context"]["context"]) == json.dumps(context)
    assert json.dumps(member["input_context"]["member_context"]) == json.dumps(context)
    assert json.dumps(member["output"]["input"]) == json.dumps(context)
    assert json.loads((directory / "scenario.json").read_text())["context"] == context
    assert result["model_calls"] == 3
    store.close()
    await client.http.aclose()


@pytest.mark.asyncio
async def test_arbitrary_model_outputs_and_separate_role_choices_are_preserved(engine):
    _chain, client, directory, model = engine
    values = [None, False, 0, 2.5, "answer", ["a", 1], {"nested": {"result": True}}]
    model.plan.update(
        members=[{"name": str(index), "persona": ""} for index in range(len(values))],
        rounds=1,
    )
    model.outputs = values
    result = await testing_runs.run_test(
        directory, options(), SETTINGS, lambda _: None, threading.Event()
    )
    persisted = json.loads((directory / "outputs.json").read_text())["outputs"]
    assert json.dumps([row["output"] for row in persisted]) == json.dumps(values)
    assert result["model_calls"] == len(values) + 2
    await client.http.aclose()


@pytest.mark.parametrize(
    "output", [None, False, 0, 3.5, "plain text", [1, {"a": 2}], {"any": "shape"}]
)
def test_decision_accepts_arbitrary_json_output_and_free_action_labels(output):
    data = {**SUMMARY, "output": output}
    action, args, _summary, result = testing_runs._parse_decision(data)
    assert action == "RESPOND" and args == {} and result == output
    data.update(
        action="arbitrary task label",
        action_args={"post_id": "not constrained to social data"},
    )
    action, args, _summary, result = testing_runs._parse_decision(data)
    assert action == data["action"] and args == data["action_args"] and result == output


@pytest.mark.parametrize(
    "bad",
    [
        {"mode": "demo"},
        {"mode": "model"},
        {"members": []},
        {"rounds": 0},
        {"rounds": True},
    ],
)
def test_removed_modes_manual_members_and_invalid_steps_are_rejected(bad):
    with pytest.raises((ValueError, TypeError)):
        testing_runs._validate_options(options(**bad))


@pytest.mark.parametrize(
    "plan",
    [
        {},
        {**SUMMARY, "members": [], "rounds": 1},
        {**SUMMARY, "members": [{"name": ""}], "rounds": 1},
        {**SUMMARY, "members": [{"name": "A", "persona": False}], "rounds": 1},
        {**SUMMARY, "members": [{"name": "A"}], "rounds": False},
    ],
)
def test_invalid_orchestration_plan_has_no_fabricated_fallback(plan):
    with pytest.raises((CaptureError, ValueError, TypeError)):
        testing_runs._parse_plan(plan)


def test_member_and_step_counts_have_no_artificial_cap_and_context_is_not_truncated():
    model = Model(members=9, rounds=11)
    plan, _summary = testing_runs._parse_plan(model.plan)
    assert len(plan["members"]) == 9 and plan["rounds"] == 11
    context = {
        "context": "arbitrary",
        "member_context": None,
        "prior_outputs": [
            {"event_id": str(i), "output": "x" * 9000} for i in range(50)
        ],
    }
    assert (
        json.loads(
            testing_runs._prompt({"name": "A", "agent_id": 0}, context, 12)[-1][
                "content"
            ]
        )["input_context"]
        == context
    )


@pytest.mark.asyncio
async def test_step_override_is_explicit_in_orchestrator_input_and_applied_to_execution(
    engine,
):
    _chain, client, directory, model = engine
    result = await testing_runs.run_test(
        directory, options(rounds=1), SETTINGS, lambda _: None, threading.Event()
    )
    plan_request = json.loads(model.requests[0]["messages"][-1]["content"])
    assert plan_request["requested_rounds"] == 1
    assert result["model_calls"] == 5
    scenario = json.loads((directory / "scenario.json").read_text())
    assert scenario["rounds"] == 1 and scenario["plan"]["rounds"] == 2
    await client.http.aclose()


def test_depleted_provider_credits_are_actionable_without_exposing_raw_error():
    error = RuntimeError("fixture-secret")
    error.status_code = 402
    reason = testing_runs._failure_reason(error)
    assert "credits" in reason and "API key" in reason
    assert "fixture-secret" not in reason


def test_generated_plan_cannot_silently_drop_misnamed_persona_instructions():
    observed = {
        **SUMMARY,
        "members": [
            {"name": "arithmetic", "personaInstructions": "Compute 2 + 2 accurately"}
        ],
        "rounds": 1,
    }
    with pytest.raises(CaptureError, match="instructions"):
        testing_runs._parse_plan(observed)


@pytest.mark.parametrize("phase", ["planner", "member", "synthesis"])
def test_each_prompt_includes_an_exact_json_example_accepted_by_its_parser(phase):
    context = {"context": "Compute 2 + 2", "prior_outputs": []}
    messages = {
        "planner": lambda: testing_runs._planning_prompt(context["context"], None),
        "member": lambda: testing_runs._prompt(
            {"name": "Arithmetic", "agent_id": 0}, context, 1
        ),
        "synthesis": lambda: testing_runs._synthesis_prompt(context),
    }[phase]()
    example = json.loads(messages[0]["content"].rsplit("\n", 1)[-1])
    if phase == "planner":
        plan, summary = testing_runs._parse_plan(example)
        assert plan["members"][0]["persona"] and plan["rounds"] > 0
    else:
        _action, _arguments, summary, _output = testing_runs._parse_decision(example)
    assert summary["decision_summary"] and isinstance(
        summary["selection_reasons"], list
    )
    assert isinstance(summary["salient_observations"], list)


def test_managed_planning_schema_rejects_the_observed_wrong_field_names_and_types():
    from jsonschema import ValidationError, validate

    settings = {**SETTINGS, "llm_base_url": "http://127.0.0.1:8081/v1"}
    response_format = testing_runs._response_format(settings, planning=True)
    assert response_format["type"] == "json_schema"
    schema = response_format["json_schema"]["schema"]
    validate(Model().plan, schema)
    invalid = [
        {
            "members": [{"name": "arithmetic", "personaInstructions": "Compute 2 + 2"}],
            "rounds": 1,
            "explanation": "Do arithmetic",
            "selection_reasons": "",
            "salient_observations": "",
        },
        {**Model().plan, "members": []},
        {**Model().plan, "rounds": 0},
        {**Model().plan, "rounds": True},
        {**Model().plan, "selection_reasons": []},
    ]
    for value in invalid:
        with pytest.raises(ValidationError):
            validate(value, schema)


@pytest.mark.parametrize(
    "output",
    [None, False, 0, "free text", [1, False], {"nested": {"anything": [None, 0]}}, 3.5],
)
def test_managed_decision_schema_preserves_arbitrary_json_outputs(output):
    from jsonschema import validate

    response_format = testing_runs._response_format(
        {"provider": "local", "llm_base_url": "http://127.0.0.1:8081/v1"}
    )
    schema = response_format["json_schema"]["schema"]
    envelope = {
        **SUMMARY,
        "output": output,
        "action": "FREE_ACTION",
        "action_args": {"arbitrary": [False, None, {"x": 0}]},
    }
    validate(envelope, schema)
    assert json.dumps(testing_runs._parse_decision(envelope)[-1]) == json.dumps(output)
    assert schema["properties"]["output"] == {}


@pytest.mark.parametrize(
    "settings",
    [
        {"provider": "local", "llm_base_url": "http://127.0.0.1:11434/v1"},
        {"provider": "local", "llm_base_url": "http://127.0.0.1:8082/v1"},
        {
            "provider": "gemini",
            "llm_base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        },
        {"provider": "openai-compatible", "llm_base_url": "http://127.0.0.1:8081/v1"},
    ],
)
def test_other_providers_keep_the_existing_json_object_protocol(settings):
    assert testing_runs._response_format(settings, planning=True) == {
        "type": "json_object"
    }
    assert testing_runs._response_format(settings) == {"type": "json_object"}


@pytest.mark.asyncio
async def test_managed_model_uses_schemas_for_all_phases_without_extra_calls(engine):
    _chain, client, directory, model = engine
    result = await testing_runs.run_test(
        directory,
        options(),
        {**SETTINGS, "llm_base_url": "http://127.0.0.1:8081/v1"},
        lambda _: None,
        threading.Event(),
    )
    assert result["model_calls"] == len(model.requests) == 8
    for index, request in enumerate(model.requests):
        response_format = request["response_format"]
        assert response_format["type"] == "json_schema"
        required = response_format["json_schema"]["schema"]["required"]
        assert ("members" in required) is (index == 0)
        assert ("output" in required) is (index != 0)
    await client.http.aclose()


def test_managed_schema_uses_the_native_b11856_wrapper_not_the_ignored_flat_form():
    response_format = testing_runs._response_format(
        {"provider": "local", "llm_base_url": "http://127.0.0.1:8081/v1"}, planning=True
    )
    assert "schema" not in response_format
    assert response_format["json_schema"]["strict"] is True
    assert response_format["json_schema"]["name"] == "mirofish_plan"
    assert response_format["json_schema"]["schema"]["type"] == "object"


@pytest.mark.asyncio
async def test_capture_error_retains_static_validator_detail(engine):
    _chain, client, directory, model = engine
    model.plan.pop("decision_summary")
    with pytest.raises(CaptureError):
        await testing_runs.run_test(
            directory, options(), SETTINGS, lambda _: None, threading.Event()
        )
    store = AuditStore(directory / "audit/audit.sqlite3")
    record = next(
        record
        for record in store.iterate(store.run()["run_id"])
        if record["kind"] == "capture_error"
    )
    assert record["validation_error"] == "decision_summary must be nonempty text"
    store.close()
    await client.http.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("managed", [True, False])
async def test_native_wire_omits_only_system_example_values_preserving_context(
    engine, managed
):
    _chain, client, directory, model = engine
    marker = "\nUse exactly these envelope field names and list/object types; output and member context may have any JSON type. Replace the example values with your actual task-specific response; do not copy the placeholders:\n"
    original_context = {
        "task": "Compute 2 + 2",
        "literal_text": marker + "A stated reason for that choice",
    }
    member_context = {"also_literal": marker + "A stated reason for that choice"}
    model.plan.update(
        members=[
            {
                "name": "Arithmetic",
                "persona": "Compute accurately",
                "context": member_context,
            }
        ],
        rounds=1,
    )
    settings = {
        **SETTINGS,
        "llm_base_url": "http://127.0.0.1:8081/v1"
        if managed
        else "http://127.0.0.1:11434/v1",
    }
    result = await testing_runs.run_test(
        directory,
        options(context=original_context),
        settings,
        lambda _: None,
        threading.Event(),
    )
    assert result["model_calls"] == len(model.requests) == 3
    for request in model.requests:
        system = request["messages"][0]["content"]
        assert ("A stated reason for that choice" in system) is (not managed)
        supplied = json.loads(request["messages"][-1]["content"])
        actual_context = (
            supplied["context"]
            if supplied["task"] == "SPAWN_SWARM"
            else supplied["input_context"]["context"]
        )
        assert actual_context == original_context
        if supplied["task"] == "MEMBER_DECISION":
            assert supplied["input_context"]["member_context"] == member_context
    await client.http.aclose()
