import json

import pytest
from app.api.audit import audit_bp
from app.services.simulation_runner import SimulationRunner
from flask import Flask
from mirofish_audit.records import target_references
from mirofish_audit.store import AuditStore


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(SimulationRunner, "RUN_STATE_DIR", str(tmp_path))
    directory = tmp_path / "sim-1"
    directory.mkdir()
    store = AuditStore(directory / "audit/audit.sqlite3")
    run = store.create_run("sim-1", "genesis", "signer")
    first = store.append(
        run,
        "decision",
        platform="twitter",
        round_num=1,
        agent_id=1,
        entity_uuid="entity-1",
        action="LIKE_POST",
        decision_summary="Support the post",
        source_references=target_references("twitter", "like_post", {"post_id": 7}),
    )
    second = store.append(
        run,
        "outcome",
        platform="twitter",
        round_num=1,
        agent_id=1,
        entity_uuid="entity-1",
        action="LIKE_POST",
        decision_id=first["event_id"],
        success=True,
    )
    app = Flask(__name__)
    app.register_blueprint(audit_bp, url_prefix="/api/simulation")
    return app.test_client(), store, run, first, second, tmp_path


def test_status_pagination_and_filters(api):
    client, _store, _run, first, second, _ = api
    status = client.get("/api/simulation/sim-1/audit/status").json["data"]
    assert status["records"] == status["pending_records"] == 2
    assert status["genesis_hash"] == "genesis"
    page = client.get("/api/simulation/sim-1/audit/events?limit=1").json["data"]
    assert page["events"][0]["event_id"] == first["event_id"]
    next_page = client.get(
        f"/api/simulation/sim-1/audit/events?cursor={page['next_cursor']}&platform=twitter&agent_id=1&round=1"
    ).json["data"]
    assert [r["event_id"] for r in next_page["events"]] == [second["event_id"]]
    assert (
        client.get("/api/simulation/sim-1/audit/events?limit=1001").status_code == 400
    )
    assert (
        client.get("/api/simulation/sim-1/audit/events?cursor=bad").status_code == 400
    )
    assert (
        client.get("/api/simulation/sim-1/audit/status?run_id=missing").status_code
        == 404
    )


def test_graph_has_resolvable_typed_edges_and_entity_identity(api):
    client, _, _, first, second, _ = api
    response = client.get("/api/simulation/sim-1/audit/graph")
    graph = json.loads(response.data)
    ids = {n["id"] for n in graph["nodes"]}
    assert len(ids) == len(graph["nodes"])
    assert all(e["source"] in ids and e["target"] in ids for e in graph["edges"])
    assert {e["type"] for e in graph["edges"]} == {
        "authored",
        "like_post",
        "precedes",
        "outcome",
    }
    assert any(
        n.get("entity_uuid") == "entity-1" and n["type"] == "agent"
        for n in graph["nodes"]
    )
    assert {first["event_id"], second["event_id"]} <= ids


def test_legacy_run_is_unaudited_without_creating_files(api):
    client, _, _, _, _, root = api
    legacy = root / "legacy"
    legacy.mkdir()
    assert (
        client.get("/api/simulation/legacy/audit/status").json["data"]["status"]
        == "unaudited"
    )
    assert list(legacy.iterdir()) == []
    assert client.get("/api/simulation/legacy/audit/graph").status_code == 404
    assert client.get("/api/simulation/missing/audit/status").status_code == 404


def test_verify_pending_event_does_not_require_signer_secret(api):
    client, _, _, first, _, _ = api
    response = client.get(
        f"/api/simulation/sim-1/audit/events/{first['event_id']}/verify"
    )
    assert response.json["data"]["status"] == "pending"
