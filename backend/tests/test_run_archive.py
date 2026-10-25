import json

import pytest

from app.services.simulation_runner import SimulationRunner


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def sim(tmp_path, monkeypatch):
    monkeypatch.setattr(SimulationRunner, "RUN_STATE_DIR", str(tmp_path))
    SimulationRunner._run_states.clear()
    root = tmp_path / "sim_x"
    write(root / "run_state.json", json.dumps({
        "simulation_id": "sim_x", "runner_status": "completed", "started_at": "2026-10-24T21:28:46.1",
        "completed_at": "2026-10-24T21:46:00", "total_rounds": 10, "current_round": 10,
        "twitter_actions_count": 3, "reddit_actions_count": 2}))
    action = {"round": 1, "timestamp": "2026-10-24T21:30:00", "agent_id": 4, "agent_name": "BisonFi",
              "action_type": "CREATE_POST", "action_args": {"content": "hello", "post_id": 7}}
    write(root / "twitter" / "actions.jsonl", json.dumps({"event_type": "round_start", "round": 1}) + "\n" + json.dumps(action) + "\n")
    write(root / "twitter_simulation.db", "db")
    write(root / "simulation_config.json", "{}")
    return root


def test_restart_archives_the_previous_run_instead_of_deleting_it(sim):
    result = SimulationRunner.cleanup_simulation_logs("sim_x")
    assert result["success"] and result["archived_run"] == "20261024T212846"
    archive = sim / "runs" / "20261024T212846"
    assert (archive / "twitter" / "actions.jsonl").exists() and (archive / "twitter_simulation.db").exists()
    assert not (sim / "run_state.json").exists() and not (sim / "twitter" / "actions.jsonl").exists()
    assert (sim / "simulation_config.json").exists()  # setup files stay
    meta = json.loads((archive / "meta.json").read_text(encoding="utf-8"))
    assert meta["total_rounds"] == 10 and meta["total_actions_count"] == 5 and meta["runner_status"] == "completed"


def test_archived_runs_are_listed_and_their_feed_is_readable(sim):
    SimulationRunner.cleanup_simulation_logs("sim_x")
    runs = SimulationRunner.list_runs("sim_x")
    assert [r["kind"] for r in runs] == ["archived"] and runs[0]["has_feed"]
    [action] = SimulationRunner.get_archived_actions("sim_x", runs[0]["id"])
    assert action.platform == "twitter" and action.agent_name == "BisonFi" and action.action_args["post_id"] == 7


def test_archive_ids_are_validated(sim):
    with pytest.raises(ValueError):
        SimulationRunner.get_archived_actions("sim_x", "../secrets")


def test_second_archive_of_the_same_start_gets_a_new_folder(sim):
    SimulationRunner.cleanup_simulation_logs("sim_x")
    write(sim / "run_state.json", json.dumps({"started_at": "2026-10-24T21:28:46.1", "runner_status": "stopped"}))
    assert SimulationRunner.cleanup_simulation_logs("sim_x")["archived_run"] == "20261024T212846-2"
