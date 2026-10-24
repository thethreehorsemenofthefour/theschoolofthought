import asyncio
import json
import threading
from types import SimpleNamespace

import pytest
from mirofish_audit import testing_runs
from mirofish_audit.records import CaptureError
from mirofish_audit.store import AuditStore


def options(mode="demo", rounds=3):
    return {
        "mode": mode,
        "context": {
            "task": "Transform the supplied values",
            "values": [1, False, None, {"name": "example"}],
        },
        "rounds": rounds,
        "members": [
            {
                "name": "Alex",
                "persona": "Extract useful structure",
                "context": {"format": "table"},
            },
            {"name": "Blair", "persona": "Check the output", "context": ["checks", 2]},
            {"name": "Casey", "persona": "Provide another useful result"},
        ],
    }


@pytest.fixture
def engine(network, monkeypatch, tmp_path):
    chain, client, _store, _run = network
    monkeypatch.setattr(testing_runs, "SolanaClient", lambda _config: client)
    return chain, client, tmp_path / "swarm-test"


@pytest.mark.asyncio
async def test_demo_publishes_every_actor_each_round_and_preserves_profiles(engine):
    chain, client, directory = engine
    updates = []
    result = await testing_runs.run_test(
        directory, options(), {}, updates.append, threading.Event()
    )
    assert result["status"] == "completed"
    assert result["model_calls"] == 0
    assert result["pending_records"] == 0
    store = AuditStore(directory / "audit/audit.sqlite3")
    records = list(store.iterate(result["run_id"]))
    decisions = [record for record in records if record["kind"] == "decision"]
    outcomes = [record for record in records if record["kind"] == "outcome"]
    assert len(decisions) == len(outcomes) == 9
    assert {record["action"] for record in decisions} == {"RESPOND"}
    assert {record["platform"] for record in decisions} == {"swarm"}
    assert all(record["summary_source"] == "fixture" for record in decisions)
    assert all(
        record["decision_id"] in {d["event_id"] for d in decisions}
        for record in outcomes
    )
    starts = [record for record in records if record["kind"] == "run_start"]
    assert starts[0]["context"] == options()["context"]
    assert [member["persona"] for member in starts[0]["agents"]] == [
        m["persona"] for m in options()["members"]
    ]
    scenario = json.loads((directory / "scenario.json").read_text())
    assert scenario["run_id"] == result["run_id"]
    assert len({m["entity_uuid"] for m in scenario["members"]}) == 3
    outputs = json.loads((directory / "outputs.json").read_text())
    assert len(outputs["outputs"]) == result["outputs"] == 9
    assert outputs["context"] == options()["context"]
    for record in decisions:
        assert record["input_context"]["context"] == options()["context"]
        assert (
            len(record["input_context"]["prior_outputs"])
            == (record["round_num"] - 1) * 3
        )
        assert record["context_parent_ids"] == [
            prior["event_id"] for prior in record["input_context"]["prior_outputs"]
        ]
        assert record["output"]["context"] == options()["context"]
    assert not (directory / "social_state.json").exists()
    assert sum(update["status"] == "waiting_for_finality" for update in updates) == 4
    assert chain.transactions
    store.close()
    await client.http.aclose()


class Model:
    def __init__(self, malformed=False):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))
        self.requests = []
        self.malformed = malformed

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        supplied = json.loads(kwargs["messages"][-1]["content"])
        data = {
            "output": {
                "input": supplied["input_context"]["context"],
                "member": supplied["name"],
            },
            "action": "CUSTOM_TRANSFORM",
            "action_args": {"arbitrary": {"nested": [1, 2]}},
            "decision_summary": "Return the requested structured result",
            "selection_reasons": ["This result addresses the supplied context"],
            "salient_observations": ["All earlier outputs were provided"],
        }
        content = "invalid JSON" if self.malformed else json.dumps(data)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )

    async def close(self):
        pass


@pytest.mark.asyncio
async def test_gemini_compatible_model_uses_one_request_per_actor_round_without_persisting_key(
    engine, monkeypatch
):
    import openai

    _chain, client, directory = engine
    model = Model()
    construction = []

    def factory(**kwargs):
        construction.append(kwargs)
        return model

    monkeypatch.setattr(openai, "AsyncOpenAI", factory)
    secret = "unit-test-key-that-must-not-appear-in-artifacts"
    settings = {
        "provider": "gemini",
        "llm_model": "user-model-id",
        "llm_api_key": secret,
        "allow_remote_llm": True,
    }
    result = await testing_runs.run_test(
        directory, options("model", 2), settings, lambda _: None, threading.Event()
    )
    assert result["model_calls"] == len(model.requests) == 6
    assert construction[0]["base_url"] == testing_runs.GEMINI_BASE_URL
    assert construction[0]["api_key"] == secret
    for file in directory.rglob("*"):
        if file.is_file():
            assert secret.encode() not in file.read_bytes()
    for request in model.requests:
        assert secret not in json.dumps(request)
        assert "max_tokens" not in request and "max_completion_tokens" not in request
        supplied = json.loads(request["messages"][-1]["content"])
        assert supplied["input_context"]["context"] == options()["context"]
        assert (
            len(supplied["input_context"]["prior_outputs"])
            == (supplied["step"] - 1) * 3
        )
    await construction[0]["http_client"].aclose()
    await client.http.aclose()


@pytest.mark.asyncio
async def test_remote_model_requires_explicit_opt_in_before_any_rpc_or_model_call(
    tmp_path, monkeypatch
):
    def unexpected(_):
        raise AssertionError("Must not initialize RPC before permission validation")

    monkeypatch.setattr(testing_runs, "SolanaClient", unexpected)
    with pytest.raises(ValueError, match="Enable remote model calls"):
        await testing_runs.run_test(
            tmp_path,
            options("model"),
            {"provider": "gemini", "llm_model": "user-model", "llm_api_key": "a-key"},
            lambda _: None,
            threading.Event(),
        )


@pytest.mark.asyncio
async def test_invalid_model_response_is_recorded_and_stops_before_next_round(
    engine, monkeypatch
):
    import openai

    _chain, client, directory = engine
    model = Model(malformed=True)
    transports = []

    def factory(**kwargs):
        transports.append(kwargs["http_client"])
        return model

    monkeypatch.setattr(openai, "AsyncOpenAI", factory)
    with pytest.raises(CaptureError, match="Round capture failed"):
        await testing_runs.run_test(
            directory,
            options("model"),
            {"provider": "local", "llm_model": "local-model"},
            lambda _: None,
            threading.Event(),
        )
    assert len(model.requests) == 3
    store = AuditStore(directory / "audit/audit.sqlite3")
    run = store.run()
    assert run["status"] == "capture_failed"
    records = list(store.iterate(run["run_id"]))
    assert len([r for r in records if r["kind"] == "capture_error"]) == 3
    assert not [r for r in records if r["kind"] == "decision"]
    assert store.status(run["run_id"])["pending_records"] == 0
    store.close()
    for transport in transports:
        await transport.aclose()
    await client.http.aclose()


@pytest.mark.asyncio
async def test_stop_interrupts_finality_wait_and_retains_records(engine, monkeypatch):
    _chain, client, directory = engine
    entered = asyncio.Event()

    async def blocked(self, stop):
        entered.set()
        await stop.wait()
        raise asyncio.CancelledError

    monkeypatch.setattr(testing_runs.MemoPublisher, "flush", blocked)
    stop = threading.Event()
    task = asyncio.create_task(
        testing_runs.run_test(directory, options(), {}, lambda _: None, stop)
    )
    await asyncio.wait_for(entered.wait(), timeout=1)
    stop.set()
    result = await asyncio.wait_for(task, timeout=1)
    assert result["status"] == "stopped"
    assert result["pending_records"] > 0
    assert (directory / "outputs.json").exists()
    await client.http.aclose()


@pytest.mark.parametrize(
    "output", [None, False, 0, 3.5, "plain text", [1, {"a": 2}], {"any": "shape"}]
)
def test_decision_accepts_arbitrary_json_output_and_free_action_labels(output):
    data = {
        "output": output,
        "decision_summary": "Return an appropriate task result",
        "selection_reasons": ["It addresses the input"],
        "salient_observations": [],
    }
    action, args, _summary, result = testing_runs._parse_decision(data)
    assert action == "RESPOND" and args == {} and result == output
    data.update(
        action="arbitrary task label",
        action_args={"post_id": "not constrained to social data"},
    )
    action, args, _summary, result = testing_runs._parse_decision(data)
    assert (
        action == "arbitrary task label"
        and args == data["action_args"]
        and result == output
    )


def test_context_history_is_not_truncated_and_member_step_counts_have_no_artificial_caps():
    data = options(rounds=11)
    data["members"] = [{"name": str(index), "persona": ""} for index in range(9)]
    testing_runs._validate_options(data)
    context = {
        "context": "some arbitrary context",
        "member_context": None,
        "prior_outputs": [
            {"event_id": str(index), "output": "x" * 9000} for index in range(50)
        ],
    }
    messages = testing_runs._prompt(data["members"][0], context, 12)
    assert json.loads(messages[-1]["content"])["input_context"] == context


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "context",
    [None, False, 0, "arbitrary instructions", [1, None], {"values": [False, 0]}],
)
async def test_arbitrary_context_survives_the_full_demo_pipeline(engine, context):
    _chain, client, directory = engine
    supplied = options(rounds=1)
    supplied["context"] = context
    supplied["members"] = [{"name": "Worker", "persona": ""}]
    result = await testing_runs.run_test(
        directory, supplied, {}, lambda _: None, threading.Event()
    )
    store = AuditStore(directory / "audit/audit.sqlite3")
    decision = next(
        record
        for record in store.iterate(result["run_id"])
        if record["kind"] == "decision"
    )
    assert json.dumps(decision["input_context"]["context"]) == json.dumps(context)
    assert json.dumps(decision["output"]["context"]) == json.dumps(context)
    assert json.loads((directory / "scenario.json").read_text())["context"] == context
    store.close()
    await client.http.aclose()


@pytest.mark.asyncio
async def test_arbitrary_model_outputs_are_persisted_without_domain_conversion(
    engine, monkeypatch
):
    import openai

    _chain, client, directory = engine
    values = [None, False, 0, 2.5, "answer", ["a", 1], {"nested": {"result": True}}]
    model = Model()
    transports = []

    async def create(**kwargs):
        index = len(model.requests)
        model.requests.append(kwargs)
        envelope = {
            "output": values[index],
            "decision_summary": "Return the task output",
            "selection_reasons": ["It satisfies the supplied context"],
            "salient_observations": [],
        }
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=json.dumps(envelope)))
            ]
        )

    def factory(**kwargs):
        transports.append(kwargs["http_client"])
        return model

    model.chat.completions.create = create
    monkeypatch.setattr(openai, "AsyncOpenAI", factory)
    supplied = options("model", rounds=1)
    supplied["members"] = [
        {"name": str(index), "persona": ""} for index in range(len(values))
    ]
    result = await testing_runs.run_test(
        directory,
        supplied,
        {"provider": "local", "llm_model": "local-model"},
        lambda _: None,
        threading.Event(),
    )
    persisted = json.loads((directory / "outputs.json").read_text())["outputs"]
    assert json.dumps([row["output"] for row in persisted]) == json.dumps(values)
    assert result["model_calls"] == len(values)
    for transport in transports:
        await transport.aclose()
    await client.http.aclose()


@pytest.mark.asyncio
async def test_provider_authentication_error_is_actionable_without_echoing_key(
    engine, monkeypatch
):
    import openai

    _chain, client, directory = engine
    secret = "provider-echo-secret-that-must-stay-private"
    model = Model()
    transports = []

    class AuthenticationFailure(RuntimeError):
        status_code = 401

    async def reject(**kwargs):
        raise AuthenticationFailure(secret)

    model.chat.completions.create = reject

    def factory(**kwargs):
        transports.append(kwargs["http_client"])
        return model

    monkeypatch.setattr(openai, "AsyncOpenAI", factory)
    with pytest.raises(CaptureError, match="authentication failed") as failure:
        await testing_runs.run_test(
            directory,
            options("model", 1),
            {"provider": "local", "llm_model": "local-model", "llm_api_key": secret},
            lambda _: None,
            threading.Event(),
        )
    assert secret not in str(failure.value)
    store = AuditStore(directory / "audit/audit.sqlite3")
    assert "authentication failed" in store.run()["error"]
    for file in directory.rglob("*"):
        if file.is_file():
            assert secret.encode() not in file.read_bytes()
    store.close()
    for transport in transports:
        await transport.aclose()
    await client.http.aclose()
