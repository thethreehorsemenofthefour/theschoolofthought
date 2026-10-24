import asyncio

import pytest
from mirofish_audit.solana import MemoPublisher, verify_event
from mirofish_audit.store import AuditStore


@pytest.mark.asyncio
async def test_actual_signed_memos_finalize_and_verify(network):
    chain, client, store, run = network
    event = store.append(
        run,
        "decision",
        decision_summary="支持 the proposal 🌍",
        selection_reasons=["The cost is lower"],
        salient_observations=[],
    )
    assert await client.preflight() == (chain.genesis, str(client.keypair.pubkey()))
    await MemoPublisher(store, run, client).flush()
    assert store.status(run)["finalized_records"] == 1
    assert (await verify_event(store, run, event["event_id"], client))[
        "status"
    ] == "verified"
    assert all(len(wire) <= 1232 for wire in chain.transactions.values())
    chain.history = False
    assert (await verify_event(store, run, event["event_id"], client))[
        "status"
    ] == "unavailable"
    await client.http.aclose()


@pytest.mark.asyncio
async def test_ambiguous_send_recovers_without_duplicate_transaction(network):
    chain, client, store, run = network
    chain.timeout_after_send = True
    store.append(run, "decision", decision_summary="A concise stated reason")
    await MemoPublisher(store, run, client).flush()
    assert len(chain.transactions) == 1
    assert store.status(run)["pending_records"] == 0
    await client.http.aclose()


@pytest.mark.asyncio
async def test_confirmed_does_not_release_and_restart_reuses_signed_transaction(
    network,
):
    chain, client, store, run = network
    chain.finalize = False
    store.append(run, "decision", decision_summary="Wait for finality")
    stop = asyncio.Event()
    task = asyncio.create_task(MemoPublisher(store, run, client).flush(stop))
    while not chain.transactions:
        await asyncio.sleep(0.001)
    await asyncio.sleep(0.01)
    assert not task.done()
    assert store.status(run)["pending_records"] == 1
    assert chain.calls.count("sendTransaction") == 1
    stop.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    chain.finalize = True
    await MemoPublisher(AuditStore(store.path), run, client).flush()
    assert len(chain.transactions) == 1
    assert store.status(run)["finalized_records"] == 1
    await client.http.aclose()


@pytest.mark.asyncio
async def test_wrong_cluster_refuses_recovery(network):
    chain, client, store, run = network
    store.append(run, "decision")
    chain.genesis = "different-cluster"
    with pytest.raises(ValueError, match="original Solana cluster"):
        await MemoPublisher(store, run, client).flush()
    assert not chain.transactions
    await client.http.aclose()


@pytest.mark.asyncio
async def test_expired_unsigned_delivery_gets_new_signature(network):
    chain, client, store, run = network
    store.append(run, "decision")
    publisher = MemoPublisher(store, run, client)
    store.prepare_batch(run)
    await publisher._sign_pending()
    with store.connect() as db:
        old = db.execute("SELECT signature FROM transactions").fetchone()[0]
    chain.height = 30
    await publisher.flush()
    assert old not in chain.transactions
    with store.connect() as db:
        assert (
            db.execute(
                "SELECT state FROM transactions WHERE signature=?", (old,)
            ).fetchone()[0]
            == "expired"
        )
    assert store.status(run)["pending_records"] == 0
    await client.http.aclose()
