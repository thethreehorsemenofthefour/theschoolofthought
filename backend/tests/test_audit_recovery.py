import asyncio
import json

import pytest
from mirofish_audit import cli
from mirofish_audit.lease import AuditLease
from mirofish_audit.solana import MemoPublisher, RpcError


@pytest.mark.asyncio
async def test_recovery_records_unknown_outcome_without_reexecuting(
    network, monkeypatch
):
    chain, client, store, run = network
    monkeypatch.setattr(cli, "PROJECT_ROOT", store.path.parent)
    # CLI recovery uses the simulation-directory layout.
    monkeypatch.setattr(cli, "open_store", lambda directory: store)
    decision = store.append(
        run,
        "decision",
        platform="twitter",
        agent_id=1,
        action="CREATE_POST",
        action_args={"content": "Pending decision"},
    )
    status = await cli.recover(store.path.parent, run, client)
    assert status["status"] == "recovered"
    assert status["pending_records"] == 0
    events = list(store.iterate(run))
    unknown = [e for e in events if e["kind"] == "outcome_unknown"]
    assert len(unknown) == 1 and unknown[0]["decision_id"] == decision["event_id"]
    assert unknown[0]["success"] is None
    count = len(chain.transactions)
    assert (await cli.recover(store.path.parent, run, client))["status"] == "recovered"
    assert len(chain.transactions) == count
    await client.http.aclose()


def test_os_lease_blocks_concurrent_producers_and_releases(tmp_path):
    path = tmp_path / "producer.lock"
    with AuditLease(path), pytest.raises(RuntimeError, match="already active"):
        AuditLease(path).acquire()
    with AuditLease(path):
        pass


def test_key_creation_stays_local_is_private_and_does_not_overwrite(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(cli, "PROJECT_ROOT", tmp_path)
    result = cli.keygen("payer.json")
    key = tmp_path / "payer.json"
    assert len(json.loads(key.read_text())) == 64
    assert result["public_key"]
    assert key.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        cli.keygen("payer.json")
    with pytest.raises(ValueError, match="inside this repository"):
        cli.keygen(tmp_path.parent / "outside.json")


@pytest.mark.asyncio
async def test_rpc_outage_at_round_identity_check_waits_instead_of_aborting(
    network, monkeypatch
):
    _chain, client, store, run = network
    store.append(run, "decision")
    original = client.rpc
    calls = 0

    async def temporary_outage(method, params=None):
        nonlocal calls
        if method == "getGenesisHash" and calls == 0:
            calls += 1
            raise RpcError("Temporary local RPC restart")
        return await original(method, params)

    monkeypatch.setattr(client, "rpc", temporary_outage)
    await asyncio.wait_for(MemoPublisher(store, run, client).flush(), timeout=3)
    assert calls == 1
    assert store.status(run)["pending_records"] == 0
    await client.http.aclose()


@pytest.mark.asyncio
async def test_pruned_history_does_not_cause_duplicate_replacement(network):
    chain, client, store, run = network
    store.append(run, "decision")
    publisher = MemoPublisher(store, run, client)
    store.prepare_batch(run)
    await publisher._sign_pending()
    chain.height = 30
    chain.first_available = 200
    with pytest.raises(RpcError, match="history is unavailable"):
        await publisher._reconcile()
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
        assert db.execute("SELECT state FROM transactions").fetchone()[0] == "signed"
    assert not chain.transactions
    await client.http.aclose()


@pytest.mark.asyncio
async def test_verification_reports_tampered_on_chain_content(network):
    from mirofish_audit.solana import verify_event

    chain, client, store, run = network
    event = store.append(run, "decision", decision_summary="An explicit statement")
    await MemoPublisher(store, run, client).flush()
    signature = next(iter(chain.transactions))
    wire = bytearray(chain.transactions[signature])
    wire[-1] ^= 1
    chain.transactions[signature] = bytes(wire)
    result = await verify_event(store, run, event["event_id"], client)
    assert result["status"] == "mismatch"
    await client.http.aclose()
