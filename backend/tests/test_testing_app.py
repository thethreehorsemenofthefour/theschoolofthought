import asyncio
import json
import threading
import time

import pytest
from mirofish_audit.store import AuditStore
from mirofish_audit.testing_app import create_app, validate_options


@pytest.fixture
def app(tmp_path, monkeypatch):
    for name in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL_NAME"):
        monkeypatch.delenv(name, raising=False)
    instance = create_app(workspace=tmp_path)
    instance.config["TESTING"] = True
    return instance


def test_app_starts_without_keys_and_serves_buildless_ui(app):
    client = app.test_client()
    response = client.get("/")
    assert response.status_code == 200
    assert b'id="run-form"' in response.data
    assert b'id="member-select"' in response.data
    assert client.get("/static/app.js").status_code == 200
    settings = client.get("/api/settings").json["settings"]
    assert settings["provider"] == "gemini"
    assert "allow_remote_llm" not in settings
    assert settings["orchestrator_model"] == settings["swarm_model"] == ""
    assert "solana_rpc_url" not in settings
    assert settings["llm_api_key_set"] is False
    assert "llm_api_key" not in settings


def test_settings_keep_keys_private_and_do_not_reuse_across_providers(app):
    client = app.test_client()
    key = "fixture-secret-not-a-real-provider-key"
    response = client.post(
        "/api/settings",
        json={
            "llm_api_key": key,
            "orchestrator_model": "planner",
            "swarm_model": "worker",
        },
    )
    assert response.status_code == 200 and response.json["settings"]["llm_api_key_set"]
    assert key.encode() not in response.data
    assert key.encode() not in client.get("/api/settings").data
    settings_store = app.extensions["audit_settings"]
    assert settings_store.read()["llm_api_key"] == key
    assert settings_store.path.stat().st_mode & 0o077 == 0
    client.post("/api/settings", json={"llm_api_key": ""})
    assert settings_store.read()["llm_api_key"] == key
    response = client.post(
        "/api/settings",
        json={
            "provider": "openai-compatible",
            "llm_base_url": "https://provider.example/v1",
            "llm_api_key": "",
        },
    )
    assert response.status_code == 200
    assert response.json["settings"]["llm_api_key_set"] is False


def test_settings_keep_infrastructure_automatic_and_validate_provider_urls(app):
    client = app.test_client()
    assert (
        client.post(
            "/api/settings", json={"solana_rpc_url": "https://api.devnet.solana.com"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/settings", json={"solana_keypair_path": "../outside.json"}
        ).status_code
        == 400
    )
    assert (
        client.post("/api/settings", json={"allow_remote_llm": "true"}).status_code
        == 400
    )
    assert (
        client.post(
            "/api/settings",
            json={"llm_base_url": "https://name:secret@example.test/v1"},
        ).status_code
        == 400
    )
    client.post(
        "/api/settings",
        json={
            "orchestrator_model": "planner",
            "swarm_model": "worker",
            "llm_api_key": "fixture-key",
        },
    )
    assert client.post("/api/runs", json={"mode": "model"}).status_code == 400
    assert not app.extensions["audit_jobs"].all()


def test_cross_origin_and_dns_rebinding_writes_are_blocked(app):
    client = app.test_client()
    assert (
        client.post(
            "/api/settings", json={}, headers={"Origin": "https://outside.example"}
        ).status_code
        == 403
    )
    assert client.post("/api/settings", data="{}").status_code == 415
    assert (
        client.get("/api/settings", headers={"Host": "outside.example"}).status_code
        == 403
    )
    assert (
        client.post(
            "/api/settings", json={}, headers={"Origin": "http://localhost"}
        ).status_code
        == 200
    )


@pytest.fixture
def recorded(app):
    workspace = app.extensions["audit_settings"].workspace
    directory = workspace / ".local/test-app/runs/saved-test"
    store = AuditStore(directory / "audit/audit.sqlite3")
    run = store.create_run("saved-test", "fixture-genesis", "fixture-signer")
    store.append(
        run,
        "run_start",
        platforms=["twitter"],
        agents=[
            {
                "agent_id": 0,
                "name": "Historical member",
                "persona": "The saved persona",
                "entity_uuid": "entity-0",
            }
        ],
    )
    decisions = []
    for round_num in (1, 2):
        decision = store.append(
            run,
            "decision",
            platform="twitter",
            agent_id=0,
            round_num=round_num,
            entity_uuid="entity-0",
            action="CREATE_POST",
            action_args={"content": f"Statement {round_num}"},
            decision_summary=f"Decision {round_num}",
            selection_reasons=["A stated reason"],
            salient_observations=[],
        )
        store.append(
            run,
            "outcome",
            platform="twitter",
            agent_id=0,
            round_num=round_num,
            entity_uuid="entity-0",
            decision_id=decision["event_id"],
            action="CREATE_POST",
            success=True,
            result={"post_id": round_num},
        )
        decisions.append(decision)
    (directory / "scenario.json").write_text(
        json.dumps(
            {
                "mode": "model",
                "topic": "A local test",
                "members": [{"name": "Changed name", "persona": "Changed persona"}],
            }
        )
    )
    yield run, decisions
    store.close()


def test_members_decision_pagination_outcomes_graph_and_pending_verification(
    app, recorded
):
    client = app.test_client()
    run, decisions = recorded
    listing = client.get("/api/runs").json
    assert listing["runs"][0]["run_id"] == run
    detail = client.get(f"/api/runs/{run}").json
    assert detail["members"][0]["name"] == "Historical member"
    assert detail["members"][0]["persona"] == "The saved persona"
    assert detail["members"][0]["decision_count"] == 2
    first = client.get(
        f"/api/runs/{run}/decisions?agent_id=0&platform=twitter&limit=1"
    ).json
    assert (
        first["total"] == 2 and first["decisions"][0]["outcomes"][0]["success"] is True
    )
    second = client.get(
        f"/api/runs/{run}/decisions?cursor={first['next_cursor']}&limit=1"
    ).json
    assert second["decisions"][0]["event_id"] == decisions[1]["event_id"]
    assert client.get(f"/api/runs/{run}/decisions?cursor=bad").status_code == 400
    graph_response = client.get(f"/api/runs/{run}/graph?download=1")
    graph = graph_response.json
    assert "attachment" in graph_response.headers["Content-Disposition"]
    assert any(node.get("decision_summary") == "Decision 1" for node in graph["nodes"])
    event_id = decisions[0]["event_id"]
    assert (
        client.get(f"/api/runs/{run}/verify/{event_id}").json["verification"]["status"]
        == "pending"
    )
    assert client.get("/api/runs/missing").status_code == 404


def test_jobs_prepare_solana_resolve_models_can_stop_and_store_no_credentials(
    tmp_path, monkeypatch
):
    entered = threading.Event()

    async def engine(directory, options, settings, progress, stop):
        entered.set()
        while not stop.is_set():
            await asyncio.sleep(0.01)
        return {"status": "stopped", "model_calls": 0}

    from unittest.mock import AsyncMock

    from mirofish_audit.solana import AuditConfig

    setup = AsyncMock(
        return_value=AuditConfig(keypair_path=tmp_path / ".local/solana/payer.json")
    )
    monkeypatch.setattr("mirofish_audit.local_solana.ensure_local_solana", setup)
    model_setup = AsyncMock()
    monkeypatch.setattr("mirofish_audit.local_model.ensure_local_model", model_setup)
    app = create_app(workspace=tmp_path, engine=engine)
    client = app.test_client()
    client.post(
        "/api/settings",
        json={
            "provider": "local",
            "llm_base_url": "http://127.0.0.1:8081/v1",
            "orchestrator_model": "planner",
            "swarm_model": "worker",
        },
    )
    response = client.post("/api/runs", json={"context": "Automatic team", "rounds": 2})
    assert response.status_code == 202
    job = response.json["job"]
    assert entered.wait(1)
    assert client.post("/api/runs", json={"context": "Another run"}).status_code == 409
    assert client.post(f"/api/jobs/{job['id']}/stop", json={}).status_code == 200
    deadline = time.monotonic() + 2
    while client.get(f"/api/jobs/{job['id']}").json["job"]["status"] != "stopped":
        assert time.monotonic() < deadline
        time.sleep(0.01)
    job_file = tmp_path / ".local/test-app/jobs" / f"{job['id']}.json"
    assert "llm_api_key" not in job_file.read_text()
    assert "fixture-key" not in job_file.read_text()
    assert setup.await_count == 1
    assert model_setup.await_count == 1


@pytest.mark.parametrize(
    "body",
    [
        {"rounds": True},
        {"rounds": 0},
        {"members": []},
        {"members": [{"name": "", "persona": "x"}]},
    ],
)
def test_invalid_run_inputs_do_not_start_workers(app, body):
    assert app.test_client().post("/api/runs", json=body).status_code == 400
    assert not app.extensions["audit_jobs"].all()


@pytest.mark.parametrize(
    "context",
    [
        None,
        False,
        0,
        "",
        "plain context",
        [1, {"x": True}],
        {"arbitrary": {"nested": [None, 1]}},
    ],
)
def test_context_is_task_agnostic_and_not_coerced(app, context):
    settings = {**app.extensions["audit_settings"].read(), "llm_api_key": "fixture-key"}
    options = validate_options({"context": context, "rounds": 11}, settings)
    assert json.dumps(options["context"]) == json.dumps(context)
    assert options["rounds"] == 11
    assert "members" not in options and "mode" not in options


def test_swarm_stream_filters_and_context_edges_have_no_social_dependency(app):
    workspace = app.extensions["audit_settings"].workspace
    directory = workspace / ".local/test-app/runs/generic-test"
    store = AuditStore(directory / "audit/audit.sqlite3")
    run = store.create_run("generic-test", "fixture-genesis", "fixture-signer")
    first = store.append(
        run,
        "decision",
        platform="swarm",
        agent_id=0,
        round_num=1,
        input_context={
            "context": [False, 0],
            "member_context": None,
            "prior_outputs": [],
        },
        output={"anything": [1, 2]},
    )
    second = store.append(
        run,
        "decision",
        platform="swarm",
        agent_id=1,
        round_num=2,
        context_parent_ids=[first["event_id"]],
        output=False,
    )
    client = app.test_client()
    response = client.get(f"/api/runs/{run}/decisions?platform=swarm&agent_id=1").json
    assert response["decisions"][0]["output"] is False
    graph = client.get(f"/api/runs/{run}/graph").json
    assert {
        "source": first["event_id"],
        "target": second["event_id"],
        "type": "context_input",
    } in graph["edges"]
    store.close()


@pytest.mark.parametrize(
    "context",
    [None, False, 0, "original task", [1, {"a": True}], {"original": "task A"}],
)
def test_run_summary_keeps_recorded_context_and_mode_after_scenario_changes(
    app, context
):
    workspace = app.extensions["audit_settings"].workspace
    directory = workspace / ".local/test-app/runs/history-test"
    store = AuditStore(directory / "audit/audit.sqlite3")
    run = store.create_run("history-test", "fixture-genesis", "fixture-signer")
    store.append(
        run, "run_start", platform="swarm", context=context, mode="model", agents=[]
    )
    (directory / "scenario.json").write_text(
        json.dumps({"context": {"later": "task B"}, "mode": "edited"})
    )
    client = app.test_client()
    detail = client.get(f"/api/runs/{run}").json["run"]
    assert json.dumps(detail["context"]) == json.dumps(context)
    assert detail["mode"] == "model"
    summary = client.get("/api/runs").json["runs"][0]
    assert summary["mode"] == "model"
    assert summary["topic"] == (
        context if isinstance(context, str) else json.dumps(context, ensure_ascii=False)
    )
    store.close()


def test_legacy_run_summary_can_fall_back_to_current_configuration(app):
    workspace = app.extensions["audit_settings"].workspace
    directory = workspace / ".local/test-app/runs/legacy-context"
    store = AuditStore(directory / "audit/audit.sqlite3")
    run = store.create_run("legacy-context", "fixture-genesis", "fixture-signer")
    store.append(run, "run_start", platform="swarm", agents=[])
    context = {"existing": "legacy configuration"}
    (directory / "scenario.json").write_text(
        json.dumps({"context": context, "mode": "model"})
    )
    detail = app.test_client().get(f"/api/runs/{run}").json["run"]
    assert detail["context"] == context and detail["mode"] == "model"
    store.close()


def test_settings_accept_distinct_orchestrator_and_swarm_models(app):
    response = app.test_client().post(
        "/api/settings",
        json={
            "llm_api_key": "fixture-key",
            "orchestrator_model": "planner-model",
            "swarm_model": "worker-model",
        },
    )
    assert response.status_code == 200
    settings = response.json["settings"]
    assert settings["orchestrator_model"] == "planner-model"
    assert settings["swarm_model"] == "worker-model"
    assert "allow_remote_llm" not in settings
    assert "solana_rpc_url" not in settings


def test_demo_and_manual_members_are_rejected_before_jobs_start(app):
    client = app.test_client()
    for request in ({"mode": "demo"}, {"members": [{"name": "Manual"}]}):
        assert client.post("/api/runs", json=request).status_code == 400
    assert not app.extensions["audit_jobs"].all()


def test_key_is_required_before_starting_remote_run(app):
    client = app.test_client()
    assert (
        client.post("/api/runs", json={"context": "Use the input"}).status_code == 400
    )
    assert not app.extensions["audit_jobs"].all()


def test_model_discovery_returns_ids_without_credentials(app, monkeypatch):
    from unittest.mock import AsyncMock

    discover = AsyncMock(return_value=[{"id": "planner"}, {"id": "worker"}])
    monkeypatch.setattr("mirofish_audit.testing_app.discover_models", discover)
    client = app.test_client()
    client.post("/api/settings", json={"llm_api_key": "fixture-key"})
    response = client.post("/api/models", json={})
    assert response.json == {"models": [{"id": "planner"}, {"id": "worker"}]}
    assert b"fixture-key" not in response.data
    assert discover.await_count == 1


def test_recorded_spawn_and_final_output_are_inspectable_before_member_actions(app):
    root = app.extensions["audit_settings"].workspace
    directory = root / ".local/test-app/runs/orchestrated"
    store = AuditStore(directory / "audit/audit.sqlite3")
    run = store.create_run("orchestrated", "fixture-genesis", "fixture-signer")
    store.append(
        run,
        "run_start",
        platform="swarm",
        context={"task": "original"},
        mode="model",
        agents=[
            {
                "agent_id": -1,
                "name": "Orchestrator",
                "persona": "Plan and combine",
                "role": "orchestrator",
            }
        ],
        orchestrator_model="planner",
        swarm_model="worker",
    )
    planning = store.append(
        run,
        "decision",
        platform="swarm",
        agent_id=-1,
        role="orchestrator",
        action="SPAWN_SWARM",
        round_num=0,
        output={"members": ["Specialist"]},
    )
    store.append(
        run,
        "swarm_spawn",
        platform="swarm",
        agent_id=-1,
        decision_id=planning["event_id"],
        success=True,
        agents=[
            {
                "agent_id": 0,
                "name": "Specialist",
                "persona": "Original instructions",
                "context": False,
                "role": "member",
            }
        ],
        total_rounds=2,
    )
    store.append(
        run,
        "decision",
        platform="swarm",
        agent_id=-1,
        role="orchestrator",
        action="SYNTHESIZE",
        round_num=3,
        output=False,
    )
    (directory / "scenario.json").write_text(
        json.dumps(
            {
                "members": [{"agent_id": 0, "name": "Changed", "persona": "Changed"}],
                "orchestrator_model": "wrong",
                "swarm_model": "wrong",
                "final_output": True,
            }
        )
    )
    detail = app.test_client().get(f"/api/runs/{run}").json
    assert detail["run"]["member_count"] == 1
    assert detail["run"]["total_rounds"] == 2
    assert detail["run"]["orchestrator_model"] == "planner"
    assert detail["run"]["swarm_model"] == "worker"
    assert detail["run"]["final_output"] is False
    members = {m["agent_id"]: m for m in detail["members"]}
    assert members[0]["persona"] == "Original instructions"
    assert members[0]["context"] is False
    assert members[0]["persona_source"] == "swarm_spawn"
    assert members[-1]["role"] == "orchestrator"
    assert members[-1]["outcome_count"] == 1
    history = app.test_client().get(f"/api/runs/{run}/decisions?agent_id=-1").json
    assert history["decisions"][0]["outcomes"][0]["kind"] == "swarm_spawn"
    assert (
        app.test_client().get(f"/api/runs/{run}/decisions?agent_id=-1").json["total"]
        == 2
    )
    store.close()


def test_old_synthetic_runs_and_jobs_are_not_exposed(app):
    root = app.extensions["audit_settings"].workspace
    store = AuditStore(root / ".local/test-app/runs/old-fixture/audit/audit.sqlite3")
    run = store.create_run("old-fixture", "fixture-genesis", "fixture-signer")
    store.append(run, "run_start", platform="swarm", mode="demo")
    client = app.test_client()
    assert client.get("/api/runs").json["runs"] == []
    assert client.get(f"/api/runs/{run}").status_code == 404
    assert store.status(run)["records"] == 1
    store.close()


def test_run_title_is_readable_without_modifying_arbitrary_input(app):
    from mirofish_audit.testing_app import context_title

    context = {
        "purpose": "Background",
        "task": "Compare A and B",
        "records": [None, False, 0],
    }
    assert context_title(context) == "Compare A and B"
    assert context["records"] == [None, False, 0]
    assert context_title({"unfamiliar": [False, 0]}) == '{"unfamiliar": [false, 0]}'
