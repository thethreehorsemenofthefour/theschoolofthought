"""History lists briefs and projects from the start; research jobs survive restarts; runs stop at 25 rounds."""

import pytest
from flask import Flask

from app.api import history as history_api
from app.api import research as research_api
from app.services import simulation_runner


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(research_api.Config, "UPLOAD_FOLDER", str(tmp_path))
    monkeypatch.setattr(history_api.SimulationManager, "list_simulations", lambda self: [])
    monkeypatch.setattr(history_api.ProjectManager, "list_projects", classmethod(lambda cls, limit=None: []))
    app = Flask(__name__)
    app.register_blueprint(research_api.research_bp, url_prefix="/api/research")
    app.register_blueprint(history_api.history_bp, url_prefix="/api/history")
    return app.test_client()


def test_briefs_are_listed_until_launched(client):
    research_api.save_record("r-done", prompt="Should we list the token?", status="completed", title="Token listing",
                             created_at="2026-10-25T04:00:00", result={"brief": {"title": "Token listing"}})
    research_api.save_record("r-lost", prompt="Should we open in Lisbon?", status="running", created_at="2026-10-25T03:00:00")
    items = client.get("/api/history").get_json()["data"]
    assert {i["research_id"]: i["status"] for i in items} == {"r-done": "completed", "r-lost": "interrupted"}
    assert all("result" not in i for i in items)  # the list stays small

    assert client.post("/api/research/r-done/launched").status_code == 200
    assert [i["research_id"] for i in client.get("/api/history").get_json()["data"]] == ["r-lost"]


def test_saved_brief_reopens_after_a_restart(client):
    research_api.save_record("r1", prompt="Should we list the token?", status="completed", answers=[],
                             result={"brief": {"title": "Token listing"}, "markdown": "# Market brief: Token listing\n"})
    task = client.get("/api/research/r1").get_json()["data"]
    assert task["status"] == "completed" and task["result"]["brief"]["title"] == "Token listing"
    assert task["metadata"]["prompt"] == "Should we list the token?"

    research_api.save_record("r2", prompt="Half done", status="running")
    task = client.get("/api/research/r2").get_json()["data"]
    assert task["status"] == "failed" and "restarted" in task["error"]
    assert client.get("/api/research/nope").status_code == 404


def test_projects_without_a_simulation_are_listed(client, monkeypatch):
    class P:
        project_id, name, status, simulation_requirement = "proj_1", "Unnamed Project", "graph_building", "Simulate how..."
        files, created_at, updated_at = [{"filename": "london-site-decision-brief.md"}], "2026-10-25T04:10:00", None

    monkeypatch.setattr(history_api.ProjectManager, "list_projects", classmethod(lambda cls, limit=None: [P()]))
    item = client.get("/api/history").get_json()["data"][0]
    assert item["kind"] == "project" and item["status"] == "graph_building"
    assert item["title"] == "London site decision"  # from the brief's file name when there is no heading


def test_runs_never_exceed_the_round_limit(monkeypatch):
    assert simulation_runner.max_rounds_limit() == 25
    monkeypatch.setenv("SIMULATION_MAX_ROUNDS", "12")
    assert simulation_runner.max_rounds_limit() == 12
    monkeypatch.setenv("SIMULATION_MAX_ROUNDS", "junk")
    assert simulation_runner.max_rounds_limit() == 25


def test_annotator_is_told_to_score_leanings():
    from mirofish_audit import annotator
    assert "Use the whole range" in annotator.INSTRUCTIONS
    assert "Use exactly 0 only when" in annotator.INSTRUCTIONS
