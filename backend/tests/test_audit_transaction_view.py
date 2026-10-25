"""The local transaction view that replaces Solana Explorer links for a local validator."""

import asyncio
import json

import httpx
import pytest
from flask import Flask
from solders.keypair import Keypair

from mirofish_audit import dashboard, merkle
from mirofish_audit.flask_api import create_audit_blueprint
from mirofish_audit.solana import AuditConfig, MemoPublisher, SolanaClient
from mirofish_audit.store import AuditStore

from audit_fixtures import Chain


async def anchored_store(path):
    """A store with one Merkle block published to the fake chain; returns (store, run, signature, memo)."""
    key = Keypair()
    key_path = path.parent / "payer.json"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(json.dumps(list(bytes(key))))
    chain = Chain()
    client = SolanaClient(AuditConfig(keypair_path=key_path, poll_seconds=0.001, anchor_mode="merkle"),
                          http=httpx.AsyncClient(transport=httpx.MockTransport(chain.handle)))
    path.parent.mkdir(parents=True, exist_ok=True)
    store = AuditStore(path)
    run = store.create_run("sim-1", chain.genesis, str(key.pubkey()))
    for i in range(3):
        store.append(run, "decision", agent_id=i, platform="reddit", round_num=2, action="CREATE_POST")
    await MemoPublisher(store, run, client).flush()
    await client.http.aclose()
    signature = store.batches(run)[0]["transactions"][0]["signature"]
    with store.connect() as db:
        memo = db.execute("SELECT memo FROM parts").fetchone()[0]
    return store, run, signature, memo, chain.genesis, str(key.pubkey())


def parsed_tx(signature, memo, signer, slot=42):
    """getTransaction with encoding jsonParsed, as a validator returns it for a memo."""
    return {
        "slot": slot, "blockTime": 1_792_873_817, "version": "legacy",
        "transaction": {"signatures": [signature], "message": {
            "accountKeys": [{"pubkey": signer, "signer": True, "writable": True, "source": "transaction"},
                            {"pubkey": dashboard.MEMO_PROGRAM, "signer": False, "writable": False, "source": "transaction"}],
            "recentBlockhash": "11111111111111111111111111111111",
            "instructions": [{"parsed": memo, "program": "spl-memo", "programId": dashboard.MEMO_PROGRAM, "stackHeight": 1}]}},
        "meta": {"err": None, "fee": 5000, "computeUnitsConsumed": 48778,
                 "logMessages": [f"Program {dashboard.MEMO_PROGRAM} invoke [1]", f'Program log: Memo (len {len(memo)}): "{memo}"']},
    }


def test_explorer_links_only_for_clusters_the_public_explorer_can_reach():
    assert dashboard.explorer_url("tx", "abc", "http://127.0.0.1:8899") is None
    assert dashboard.explorer_url("tx", "abc", "http://localhost:8899") is None
    assert dashboard.explorer_url("tx", "abc", "http://192.168.1.20:8899") is None
    assert dashboard.explorer_url("tx", "abc", "https://api.devnet.solana.com") == "https://explorer.solana.com/tx/abc?cluster=devnet"
    assert "customUrl=" in dashboard.explorer_url("tx", "abc", "https://rpc.example.com")
    assert dashboard.rpc_label("https://user:secret@rpc.example.com:8443/key/abc") == "rpc.example.com:8443"


@pytest.mark.asyncio
async def test_transaction_view_decodes_the_memo_and_finds_its_block(tmp_path):
    store, run, signature, memo, genesis, signer = await anchored_store(tmp_path / "audit.sqlite3")
    chain = {"genesis": genesis, "tx": parsed_tx(signature, memo, signer),
             "status": {"confirmationStatus": "finalized", "confirmations": None}}
    view = dashboard.transaction_view(store, signature, chain, "http://127.0.0.1:8899")
    batch = store.batches(run)[0]
    assert view["local"] and view["explorer_url"] is None and view["rpc"] == "127.0.0.1:8899"
    assert view["anchors"]["batch_id"] == batch["batch_id"] and view["anchors"]["label"] == "Round 2 · Topic Community"
    assert view["anchors"]["root_matches_records"] and view["same_cluster"] and view["signer_matches_run"]
    assert view["memos"] == [{"text": memo, "kind": "merkle", **merkle.parse_memo(memo), "matches_block": True}]
    assert view["fee"] == 5000 and view["confirmation"] == "finalized" and view["success"]
    assert view["instructions"] == [{"program": "Memo", "program_id": dashboard.MEMO_PROGRAM}]


@pytest.mark.asyncio
async def test_transaction_view_reads_memos_from_logs_and_flags_a_foreign_root(tmp_path):
    store, run, signature, memo, genesis, signer = await anchored_store(tmp_path / "audit.sqlite3")
    tx = parsed_tx(signature, memo, signer)
    tx["transaction"]["message"]["instructions"] = [{"programIdIndex": 1, "accounts": [0], "data": "x"}]
    view = dashboard.transaction_view(store, signature, {"genesis": genesis, "tx": tx}, "http://127.0.0.1:8899")
    assert view["memos"][0]["kind"] == "merkle" and view["memos"][0]["matches_block"]

    other = merkle.memo("ab" * 32, 3, 1, 3)
    view = dashboard.transaction_view(store, signature, {"genesis": "elsewhere", "tx": parsed_tx(signature, other, "Other")},
                                      "http://127.0.0.1:8899")
    assert not view["memos"][0]["matches_block"] and not view["same_cluster"] and not view["signer_matches_run"]


@pytest.mark.asyncio
async def test_transaction_view_without_the_validator_still_names_the_block(tmp_path):
    store, run, signature, *_ = await anchored_store(tmp_path / "audit.sqlite3")
    view = dashboard.transaction_view(store, signature, {"error": "Solana getGenesisHash request unavailable"}, "http://127.0.0.1:8899")
    assert view["error"] and not view["found"] and view["anchors"]["record_count"] == 3
    unknown = dashboard.transaction_view(store, "1" * 88, {"genesis": "g", "tx": None}, "http://127.0.0.1:8899")
    assert unknown["anchors"] is None and not unknown["found"]


def test_transaction_route_reads_the_validator(tmp_path, monkeypatch):
    # Sync test: the route runs its own event loop, like Flask does in production
    data_dir = tmp_path / "simulations"
    store, run, signature, memo, genesis, signer = asyncio.run(anchored_store(data_dir / "sim-1" / "audit" / "audit.sqlite3"))
    answers = {"getGenesisHash": genesis, "getTransaction": parsed_tx(signature, memo, signer),
               "getSignatureStatuses": {"value": [{"confirmationStatus": "finalized", "confirmations": None}]}}
    calls = []

    async def fake_rpc(self, method, params=None):
        calls.append((method, params))
        return answers[method]

    monkeypatch.setattr(SolanaClient, "rpc", fake_rpc)
    monkeypatch.setenv("SOLANA_RPC_URL", "http://127.0.0.1:8899")
    app = Flask(__name__)
    app.register_blueprint(create_audit_blueprint(data_dir), url_prefix="/api/audit")
    client = app.test_client()

    body = client.get(f"/api/audit/sim-1/tx/{signature}").get_json()
    assert body["success"] and body["data"]["memos"][0]["matches_block"]
    assert calls[1][1][1]["encoding"] == "jsonParsed"
    assert client.get("/api/audit/sim-1/tx/not-a-signature!").status_code in (400, 404)
    assert client.get("/api/audit/sim-1/tx/" + "0" * 88).status_code == 400  # 0 is not base58
