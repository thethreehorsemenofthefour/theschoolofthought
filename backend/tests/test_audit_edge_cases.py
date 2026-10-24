import asyncio
import json
import random
import sqlite3
import string

import pytest
from mirofish_audit.read import graph_stream
from mirofish_audit.records import CaptureError, target_references
from mirofish_audit.runtime import AuditRuntime
from mirofish_audit.solana import MemoPublisher, RpcError, verify_event
from mirofish_audit.store import AuditStore


@pytest.mark.asyncio
async def test_partially_finalized_batch_stays_pending_and_recovers_losslessly(network):
    chain, client, store, run = network
    rng = random.Random(1307)
    text = "".join(rng.choices(string.ascii_letters + string.digits, k=6000))
    event = store.append(run, "decision", decision_summary=text)
    store.prepare_batch(run)
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM parts").fetchone()[0] > 8
    publisher = MemoPublisher(store, run, client)
    await publisher._sign_pending()
    await publisher._reconcile()
    await publisher._reconcile()
    assert len(chain.transactions) == 4
    assert store.status(run)["finalized_records"] == 0
    assert (await verify_event(store, run, event["event_id"], client))[
        "status"
    ] == "pending"

    await asyncio.wait_for(
        MemoPublisher(AuditStore(store.path), run, client).flush(), timeout=3
    )
    assert store.status(run)["pending_records"] == 0
    assert (await verify_event(store, run, event["event_id"], client))[
        "status"
    ] == "verified"
    assert store.event(run, event["event_id"])["decision_summary"] == text
    await client.http.aclose()


def test_streamed_graph_excludes_events_appended_after_snapshot(tmp_path):
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("sim", "genesis", "signer")
    first = store.append(
        run,
        "decision",
        platform="twitter",
        agent_id=1,
        entity_uuid="entity-1",
        decision_summary="An initial statement",
    )
    stream = graph_stream(store, run)
    prefix = next(stream)
    later = store.append(
        run,
        "decision",
        platform="twitter",
        agent_id=2,
        entity_uuid="entity-2",
        decision_summary="A later statement",
    )
    exported = json.loads(prefix + "".join(stream))
    ids = {node["id"] for node in exported["nodes"]}
    assert exported["through_sequence"] == first["sequence"]
    assert first["event_id"] in ids
    assert later["event_id"] not in ids
    assert f"agent:{run}:twitter:2" not in ids
    assert all(
        edge["source"] in ids and edge["target"] in ids for edge in exported["edges"]
    )


def test_referenced_agent_node_retains_entity_identity_when_it_later_acts(tmp_path):
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("sim", "genesis", "signer")
    store.append(
        run,
        "decision",
        platform="twitter",
        agent_id=1,
        entity_uuid="entity-1",
        source_references=target_references("twitter", "follow", {"followee_id": 2}),
    )
    store.append(
        run, "decision", platform="twitter", agent_id=2, entity_uuid="entity-2"
    )
    exported = json.loads("".join(graph_stream(store, run)))
    agent = next(
        node for node in exported["nodes"] if node["id"] == f"agent:{run}:twitter:2"
    )
    assert agent["type"] == "agent"
    assert agent["entity_uuid"] == "entity-2"


@pytest.mark.asyncio
@pytest.mark.parametrize("raise_after_reset", [False, True])
async def test_cluster_reset_during_pending_publication_never_resigns_on_new_ledger(
    network, monkeypatch, raise_after_reset
):
    chain, client, store, run = network
    store.append(
        run, "decision", decision_summary="Keep publication on the original ledger"
    )
    original_rpc = client.rpc
    reset = False

    async def reset_after_first_send(method, params=None):
        nonlocal reset
        result = await original_rpc(method, params)
        if method == "sendTransaction" and not reset:
            reset = True
            chain.genesis = "new-ledger-after-local-validator-reset"
            chain.transactions.clear()
            chain.height = 1000
            if raise_after_reset:
                raise RpcError("RPC disconnected while the local ledger reset")
        return result

    monkeypatch.setattr(client, "rpc", reset_after_first_send)
    with pytest.raises(ValueError, match="original Solana cluster"):
        await asyncio.wait_for(MemoPublisher(store, run, client).flush(), timeout=3)
    assert chain.calls.count("sendTransaction") == 1
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
    assert store.status(run)["pending_records"] == 1
    assert not chain.transactions
    await client.http.aclose()


@pytest.mark.asyncio
async def test_swallowed_outcome_persistence_failure_still_blocks_round(
    tmp_path, monkeypatch
):
    from test_audit_runtime import Env, Tool, action

    class SwallowingEnv(Env):
        async def step(self, actions):
            try:
                return await super().step(actions)
            except sqlite3.Error:
                # CAMEL converts tool execution exceptions into tool result text.
                return None

    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("sim", "genesis", "signer")
    audit = AuditRuntime(
        store, run, None, ["twitter"], {1: {"entity_uuid": "entity-1"}}
    )
    env = SwallowingEnv()
    audit.bind(env, "twitter", tool_factory=Tool)
    audit.begin_round("twitter", 1)
    original_append = store.append

    def fail_outcome(*args, **kwargs):
        if args[1] == "outcome":
            raise sqlite3.OperationalError("simulated disk full")
        return original_append(*args, **kwargs)

    monkeypatch.setattr(store, "append", fail_outcome)
    with pytest.raises(CaptureError, match="Audit capture incomplete"):
        await env.step({env.agent: action()})
    assert env.agent.calls == [{"content": "Hello"}]
    assert audit.captures["twitter", 1].errors
    assert [event["kind"] for event in store.iterate(run)] == ["decision"]


@pytest.mark.asyncio
async def test_restart_settles_batch_when_finalized_receipts_were_already_committed(
    network,
):
    chain, client, store, run = network
    store.append(
        run,
        "decision",
        decision_summary="A complete transaction with a pending batch marker",
    )
    publisher = MemoPublisher(store, run, client)
    await publisher.flush()
    sent_before = chain.calls.count("sendTransaction")
    with store.connect() as db:
        # Reproduce a crash between the durable receipt write and batch settlement.
        db.execute("UPDATE batches SET state='pending' WHERE run_id=?", (run,))
        assert (
            db.execute(
                "SELECT COUNT(*) FROM transactions WHERE state!='finalized'"
            ).fetchone()[0]
            == 0
        )
    assert store.status(run)["pending_records"] == 1
    await asyncio.wait_for(
        MemoPublisher(AuditStore(store.path), run, client).flush(), timeout=2
    )
    assert store.status(run)["pending_records"] == 0
    assert chain.calls.count("sendTransaction") == sent_before
    await client.http.aclose()


def test_spawned_members_exist_in_graph_before_their_first_decision(tmp_path):
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("orchestrated", "genesis", "signer")
    decision = store.append(
        run,
        "decision",
        platform="swarm",
        agent_id=-1,
        entity_uuid="orchestrator-identity",
        action="SPAWN_SWARM",
    )
    spawned = store.append(
        run,
        "swarm_spawn",
        platform="swarm",
        agent_id=-1,
        entity_uuid="orchestrator-identity",
        decision_id=decision["event_id"],
        agents=[
            {
                "agent_id": 0,
                "name": "Researcher",
                "role": "member",
                "entity_uuid": "researcher-identity",
            },
            {
                "agent_id": 1,
                "name": "Reviewer",
                "role": "member",
                "entity_uuid": "reviewer-identity",
            },
        ],
    )
    exported = json.loads("".join(graph_stream(store, run)))
    nodes = {node["id"]: node for node in exported["nodes"]}
    assert nodes[f"agent:{run}:swarm:0"]["entity_uuid"] == "researcher-identity"
    assert nodes[f"agent:{run}:swarm:1"]["name"] == "Reviewer"
    assert nodes[f"agent:{run}:swarm:1"]["role"] == "member"
    assert all(
        edge["source"] in nodes and edge["target"] in nodes
        for edge in exported["edges"]
    )
    store.append(run, "decision", platform="swarm", agent_id=0)
    exported = json.loads("".join(graph_stream(store, run)))
    researcher = next(
        node for node in exported["nodes"] if node["id"] == f"agent:{run}:swarm:0"
    )
    assert researcher["entity_uuid"] == "researcher-identity"
    assert store.event(run, spawned["event_id"]) == spawned
    store.close()


def test_spawn_declaration_enriches_a_referenced_agent_without_mutating_events(
    tmp_path,
):
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("orchestrated", "genesis", "signer")
    earlier = store.append(
        run,
        "decision",
        platform="swarm",
        agent_id=-1,
        source_references=[
            {"kind": "agent", "platform": "swarm", "id": "0", "relation": "references"}
        ],
    )
    store.append(
        run,
        "swarm_spawn",
        platform="swarm",
        agent_id=-1,
        decision_id=earlier["event_id"],
        agents=[{"agent_id": 0, "name": "Worker", "entity_uuid": "declared-identity"}],
    )
    exported = json.loads("".join(graph_stream(store, run)))
    member = next(
        node for node in exported["nodes"] if node["id"] == f"agent:{run}:swarm:0"
    )
    assert member["entity_uuid"] == "declared-identity" and member["name"] == "Worker"
    assert store.event(run, earlier["event_id"]) == earlier
    store.close()
