"""Opt-in real OASIS/CAMEL + self-hosted Solana integration; no external APIs."""

import csv
import importlib.util
import json
import os
import sqlite3
import sys
from pathlib import Path

import pytest
from mirofish_audit.runtime import store_path
from mirofish_audit.store import AuditStore

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCAL_SOLANA_TESTS") != "1",
    reason="Set RUN_LOCAL_SOLANA_TESTS=1 with the local validator and funded test signer",
)


def fixture_model():
    from camel.models.stub_model import StubModel
    from camel.types import ChatCompletion, ModelType

    class Decisions(StubModel):
        def __init__(self):
            super().__init__(ModelType.STUB)
            self.calls = 0

        async def _arun(self, messages, response_format=None, tools=None):
            self.calls += 1
            message = {"role": "assistant", "content": "Done"}
            finish = "stop"
            if messages[-1]["role"] != "tool":
                args = {"content": "A fixture-generated public post"}
                schema = next(
                    t for t in tools if t["function"]["name"] == "create_post"
                )
                if "decision_summary" in schema["function"]["parameters"]["properties"]:
                    args.update(
                        decision_summary="Share a relevant public observation",
                        selection_reasons=[
                            "This fits the fixture persona's stated priorities"
                        ],
                        salient_observations=[
                            "The initial posts describe the proposal"
                        ],
                    )
                message = {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": f"fixture-call-{self.calls}",
                            "type": "function",
                            "function": {
                                "name": "create_post",
                                "arguments": json.dumps(args),
                            },
                        }
                    ],
                }
                finish = "tool_calls"
            return ChatCompletion.model_validate(
                {
                    "id": f"fixture-{self.calls}",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "stub",
                    "choices": [
                        {"index": 0, "finish_reason": finish, "message": message}
                    ],
                    "usage": {
                        "prompt_tokens": 10,
                        "completion_tokens": 20,
                        "total_tokens": 30,
                    },
                }
            )

    return Decisions()


def profiles(directory):
    directory.mkdir(parents=True)
    with (directory / "twitter_profiles.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["user_id", "name", "username", "user_char", "description"])
        writer.writerow(
            [0, "Fixture", "fixture", "A constructive participant", "Fixture account"]
        )
    (directory / "reddit_profiles.json").write_text(
        json.dumps(
            [
                {
                    "user_id": 0,
                    "username": "fixture",
                    "name": "Fixture",
                    "realname": "Fixture",
                    "bio": "Fixture account",
                    "persona": "A constructive participant",
                    "mbti": "INTJ",
                    "gender": "other",
                    "age": 30,
                    "country": "UK",
                }
            ]
        )
    )
    config = {
        "simulation_id": "native-fixture",
        "time_config": {
            "total_simulation_hours": 1,
            "minutes_per_round": 60,
            "agents_per_hour_min": 1,
            "agents_per_hour_max": 1,
            "off_peak_activity_multiplier": 1,
        },
        "agent_configs": [
            {
                "agent_id": 0,
                "entity_uuid": "fixture-entity",
                "entity_name": "Fixture",
                "activity_level": 1,
                "active_hours": list(range(24)),
            }
        ],
        "event_config": {
            "initial_posts": [
                {"poster_agent_id": 0, "content": "First proposal"},
                {"poster_agent_id": 0, "content": "Second proposal"},
            ]
        },
    }
    path = directory / "simulation_config.json"
    path.write_text(json.dumps(config))
    return path


@pytest.mark.asyncio
@pytest.mark.parametrize("platform", ["twitter", "reddit", "parallel"])
async def test_native_runners_publish_all_decisions_without_extra_model_calls(
    platform, tmp_path, monkeypatch
):
    from oasis.social_platform.platform import Platform

    async def no_embedding_recommendations(self):
        pass  # Isolate decision capture from upstream embedding downloads.

    monkeypatch.setattr(Platform, "update_rec_table", no_embedding_recommendations)
    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / f"run_{platform}_simulation.py"
    )
    spec = importlib.util.spec_from_file_location(f"native_{platform}", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    counts = []
    for audited in (False, True):
        config_path = profiles(tmp_path / ("audited" if audited else "baseline"))
        model = fixture_model()
        monkeypatch.setenv("MIROFISH_AUDIT_ENABLED", "true" if audited else "false")
        monkeypatch.setenv("SOLANA_RPC_URL", "http://127.0.0.1:8899")
        if platform == "parallel":
            monkeypatch.setattr(module, "create_model", lambda *args, _model=model, **kwargs: _model)
            monkeypatch.setattr(
                sys,
                "argv",
                [
                    str(script),
                    "--config",
                    str(config_path),
                    "--no-wait",
                    "--max-rounds",
                    "1",
                ],
            )
            await module.main()
        else:
            runner_class = getattr(module, f"{platform.title()}SimulationRunner")
            monkeypatch.setattr(runner_class, "_create_model", lambda self, _model=model: _model)
            runner = runner_class(str(config_path), wait_for_commands=False)
            await runner.run(max_rounds=1)
        counts.append(model.calls)
        if audited:
            store = AuditStore(store_path(config_path.parent))
            run = store.run()["run_id"]
            assert store.status(run)["status"] == "completed"
            assert store.status(run)["pending_records"] == 0
            decisions = [e for e in store.iterate(run) if e["kind"] == "decision"]
            expected_platforms = (
                ("twitter", "reddit") if platform == "parallel" else (platform,)
            )
            for name in expected_platforms:
                assert (
                    len(
                        [
                            e
                            for e in decisions
                            if e["platform"] == name and e["summary_source"] == "system"
                        ]
                    )
                    == 2
                )
                assert (
                    len(
                        [
                            e
                            for e in decisions
                            if e["platform"] == name and e["summary_source"] == "model"
                        ]
                    )
                    == 1
                )
                with sqlite3.connect(
                    config_path.parent / f"{name}_simulation.db"
                ) as db:
                    assert (
                        db.execute(
                            "SELECT COUNT(*) FROM trace WHERE action='create_post'"
                        ).fetchone()[0]
                        == 3
                    )
    assert counts[0] == counts[1]
    assert counts[1] > 0
