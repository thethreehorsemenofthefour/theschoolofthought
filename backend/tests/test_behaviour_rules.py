"""Agents may not repeat themselves or vote on their own posts; each turn starts with their record so far.
Scheduled events get posters like initial posts do."""

import sqlite3
import types

from mirofish_audit import runtime as rt
from app.services.simulation_config_generator import SimulationConfigGenerator, EventConfig


RUNTIME = next(c for c in vars(rt).values() if isinstance(c, type) and hasattr(c, "policy_reason"))


def bare_runtime(db_path=None):
    r = RUNTIME.__new__(RUNTIME)
    r.timeline, r.latest, r.db_paths = {}, {}, {"twitter": db_path}
    r.profiles = {3: {"entity_name": "Centrica"}, 5: {"entity_name": "ONR"}}
    return r


def capture(agent_id=3, said=(), round_num=4, last_turn=None):
    return types.SimpleNamespace(agent_id=agent_id, platform="twitter", said=list(said), round_num=round_num,
                                 last_turn_round=last_turn)


def test_similar_texts_are_caught_and_different_ones_are_not():
    a = "The Government will assess whether a UK pilot for transportable microreactors is justified before 2027."
    assert rt.too_similar(a, a)
    assert rt.too_similar(a, a + " We will consult widely.")  # same opening
    assert rt.too_similar("Our assessment stands: the pilot should be evidence-led, subject to licensing, cost and waste requirements.",
                          "Our assessment stands. The pilot should be evidence-led and subject to licensing, cost and waste requirements.")
    assert not rt.too_similar(a, "Centrica has signed a joint development agreement with X-energy for up to 6 GW across the UK.")
    assert not rt.too_similar("Short post.", "Short post.")  # too short to count as a repeat


def test_repeats_and_self_votes_are_refused(tmp_path):
    db = tmp_path / "twitter.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE user (user_id INTEGER, agent_id INTEGER)")
        c.execute("CREATE TABLE post (post_id INTEGER, user_id INTEGER)")
        c.executemany("INSERT INTO user VALUES (?, ?)", [(10, 3), (11, 5)])
        c.executemany("INSERT INTO post VALUES (?, ?)", [(1, 10), (2, 11)])
    r = bare_runtime(str(db))
    cap = capture(said=[(2, "A pilot could provide valuable evidence, but the regulatory framework must come first and funding is unresolved.")])
    assert "your own post" in r.policy_reason(cap, "like_post", {"post_id": 1})
    assert r.policy_reason(cap, "like_post", {"post_id": 2}) is None
    assert "own account" in r.policy_reason(cap, "follow", {"followee_id": 3})
    assert "repeats" in r.policy_reason(cap, "create_post", {"content": "A pilot could provide valuable evidence, but the regulatory framework must come first and funding is unresolved."})
    assert r.policy_reason(cap, "create_post", {"content": "New today: the Treasury has ruled out grant funding, so any pilot needs private capital by March."}) is None


def test_state_card_carries_own_record_and_what_changed():
    r = bare_runtime()
    me, other = capture(agent_id=3, round_num=5, last_turn=3), capture(agent_id=5, round_num=4)
    r.note_action(me, "create_post", {"content": "We back a pilot if the grid connection date is firm."}, False)
    r.note_action(other, "create_post", {"content": "ONR: a site licence is required before any deployment decision."}, False)
    r.note_action(other, "create_post", {"content": "Treasury confirms no grant funding for the pilot."}, True)  # a scheduled event
    r.latest[("twitter", 3)] = {"round": 3, "stance": 0.4, "main_points": ["Backs a pilot with conditions"]}
    card = r.state_card(me)
    assert "Centrica, round 5" in card and "for (+0.40)" in card
    assert "your last post (round 5)" in card
    assert "New development (round 4), announced by ONR" in card and "no grant funding" in card
    assert "1 new posts by others" in card
    assert "do_nothing" in card
    # the card rides on a copy of the last user message
    args, kwargs = r.with_state_card(me, ([{"role": "system", "content": "s"}, {"role": "user", "content": "feed"}], 10), {})
    assert args[0][1]["content"].startswith("feed\n\n# Your record so far")
    assert args[1] == 10


def test_scheduled_events_get_posters_and_keep_their_timing():
    agents = [types.SimpleNamespace(agent_id=0, entity_type="GovernmentAgency", influence_weight=1.0),
              types.SimpleNamespace(agent_id=1, entity_type="Company", influence_weight=0.5)]
    cfg = EventConfig(initial_posts=[{"content": "Announcement", "poster_type": "GovernmentAgency"}],
                      scheduled_events=[{"after_fraction": 0.4, "content": "Cost overrun confirmed", "poster_type": "Company"}])
    gen = SimulationConfigGenerator.__new__(SimulationConfigGenerator)  # the methods under test need no client
    out = gen._assign_initial_post_agents(cfg, agents)
    assert out.initial_posts[0]["poster_agent_id"] == 0
    assert out.scheduled_events[0] == {"after_fraction": 0.4, "content": "Cost overrun confirmed", "poster_type": "Company", "poster_agent_id": 1}
    parsed = gen._parse_event_config({"scheduled_events": [{"content": "x"}, {"nope": 1}, "bad"]})
    assert parsed.scheduled_events == [{"content": "x"}]


def test_state_card_holds_the_agent_to_its_position():
    r = bare_runtime()
    r.profiles[3] = {"entity_name": "Centrica", "stance_score": 0.7, "wants": "A funded pilot by 2028.",
                     "red_lines": "No liability for first-of-a-kind cost overruns.", "would_change_if": "The Treasury refuses any support."}
    me = capture(agent_id=3, round_num=6, last_turn=5)
    r.latest[("twitter", 3)] = {"round": 5, "stance": 0.1, "main_points": ["Now favours waiting"]}
    card = r.state_card(me)
    assert "Your position: A funded pilot by 2028." in card and "No liability" in card
    assert "drifted from your position (+0.70)" in card and "return to your position" in card
    assert "answer the post you most disagree with" in card
    r.latest[("twitter", 3)]["stance"] = 0.6
    assert "drifted" not in r.state_card(me)


def test_agent_config_keeps_a_position():
    from app.services.simulation_config_generator import AgentActivityConfig, _score
    cfg = AgentActivityConfig(agent_id=1, entity_uuid="u", entity_name="ONR", entity_type="Regulator")
    assert (cfg.stance_score, cfg.wants, cfg.red_lines, cfg.would_change_if) == (0.0, "", "", "")
    assert _score("0.8") == 0.8 and _score(3) == 1.0 and _score("x") == 0.0


def test_report_may_start_once_every_round_is_in(monkeypatch):
    from flask import Flask
    from app.api import report as report_api
    from app.services.simulation_runner import RunnerStatus

    run_state = types.SimpleNamespace(runner_status=RunnerStatus.RUNNING, simulation_id="sim_x")
    monkeypatch.setattr(report_api.SimulationManager, "get_simulation", lambda self, sid: types.SimpleNamespace(project_id="proj_x"))
    monkeypatch.setattr(report_api.SimulationRunner, "get_run_state", classmethod(lambda cls, sid: run_state))
    monkeypatch.setattr(report_api.SimulationRunner, "_check_all_platforms_completed", classmethod(lambda cls, s: True))
    monkeypatch.setattr(report_api.ZepGraphMemoryManager, "get_updater", classmethod(lambda cls, sid: object()))
    monkeypatch.setattr(report_api.ProjectManager, "get_project", classmethod(lambda cls, pid: None))
    app = Flask(__name__)
    app.register_blueprint(report_api.report_bp, url_prefix="/api/report")
    res = app.test_client().post("/api/report/generate", json={"simulation_id": "sim_x", "simulation_requirement": "Should we?"})
    assert res.status_code == 404  # past both run-status gates; stopped only by the missing project
    monkeypatch.setattr(report_api.SimulationRunner, "_check_all_platforms_completed", classmethod(lambda cls, s: False))
    res = app.test_client().post("/api/report/generate", json={"simulation_id": "sim_x", "simulation_requirement": "Should we?"})
    assert res.status_code == 409 and res.get_json()["ingestion_pending"] is True
