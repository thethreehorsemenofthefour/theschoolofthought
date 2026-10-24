"""Automatic local validator setup, with RPC/process boundaries replaced."""

import asyncio
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from mirofish_audit import local_solana
from mirofish_audit.solana import RpcError
from mirofish_audit.store import AuditStore
from solders.keypair import Keypair


@pytest.fixture
def local_chain(tmp_path, monkeypatch):
    directory = tmp_path / ".local/solana"
    ledger = directory / "ledger"
    ledger.mkdir(parents=True)
    validator = Keypair()
    (ledger / "validator-keypair.json").write_text(json.dumps(list(bytes(validator))))
    (ledger / "genesis.bin").write_bytes(b"original genesis")
    payer = Keypair()
    (directory / "payer.json").write_text(json.dumps(list(bytes(payer))))
    binary = tmp_path / ".local/tools/solana-release/bin/solana-test-validator"
    binary.parent.mkdir(parents=True)
    binary.write_text("test boundary")
    binary.chmod(0o700)
    state = SimpleNamespace(
        workspace=tmp_path,
        directory=directory,
        ledger=ledger,
        binary=binary,
        genesis="local-genesis",
        identity=str(validator.pubkey()),
        balance=1_000_000_000,
        ready=True,
        statuses=["confirmed", "finalized"],
        faucet_error=None,
        calls=[],
        starts=[],
        payer=payer,
        running=True,
        arguments=[
            str(binary),
            "--ledger",
            str(ledger),
            "--limit-blockstore-size",
            "18446744073709551615",
        ],
        exits=[],
    )

    class Client:
        def __init__(self, config, **kwargs):
            self.config = config

        @property
        def keypair(self):
            return Keypair.from_bytes(
                bytes(json.loads(self.config.keypair_path.read_text()))
            )

        async def rpc(self, method, params=None):
            state.calls.append((self.config.rpc_url, method, params))
            await asyncio.sleep(0)
            if not state.ready:
                raise RpcError("not yet ready")
            if method == "getGenesisHash":
                return state.genesis
            if method == "getIdentity":
                return {"identity": state.identity}
            if method == "getBalance":
                return {"value": state.balance}
            if method == "requestAirdrop":
                return "local-funding-signature"
            if method == "getSignatureStatuses":
                status = (
                    state.statuses.pop(0)
                    if len(state.statuses) > 1
                    else state.statuses[0]
                )
                if status == "finalized":
                    state.balance = 1_000_000_000
                return {
                    "value": [{"confirmationStatus": status, "err": state.faucet_error}]
                }
            raise AssertionError(method)

        async def preflight(self):
            assert self.config.expected_genesis_hash == state.genesis
            return state.genesis, str(self.keypair.pubkey())

        async def close(self):
            pass

    def start(args, **kwargs):
        state.starts.append((args, kwargs))
        state.ready = state.running = True
        state.arguments = args
        return SimpleNamespace(pid=12345, poll=lambda: None)

    async def terminate(ledger, pid):
        assert ledger == state.ledger
        state.exits.append(pid)
        state.ready = state.running = False

    monkeypatch.setattr(local_solana, "SolanaClient", Client)
    monkeypatch.setattr(local_solana.subprocess, "Popen", start)
    monkeypatch.setattr(local_solana, "POLL_SECONDS", 0.001)
    monkeypatch.setattr(
        local_solana,
        "_managed_validator",
        lambda *_: (12345, state.arguments) if state.running else None,
    )
    monkeypatch.setattr(
        local_solana,
        "_process_arguments",
        lambda *_: state.arguments if state.running else [],
    )
    monkeypatch.setattr(local_solana, "_request_validator_exit", terminate)
    return state


@pytest.mark.asyncio
async def test_reuses_existing_ledger_and_records_identity(local_chain, monkeypatch):
    state = local_chain
    monkeypatch.setenv("SOLANA_RPC_URL", "https://not-a-local-service.invalid")
    config = await local_solana.ensure_local_solana(state.workspace)
    saved = json.loads((state.directory / "identity.json").read_text())
    assert saved["genesis_hash"] == state.genesis
    assert saved["validator_identity"] == state.identity
    assert saved["signer"] == str(state.payer.pubkey())
    assert config.expected_genesis_hash == state.genesis
    assert config.keypair_path == state.directory / "payer.json"
    assert not state.starts
    assert all(url == "http://127.0.0.1:8899" for url, _, _ in state.calls)
    assert "requestAirdrop" not in [method for _, method, _ in state.calls]


@pytest.mark.asyncio
async def test_starts_detached_validator_and_waits_for_finalized_funding(local_chain):
    state = local_chain
    state.ready, state.balance = False, 0
    config = await local_solana.ensure_local_solana(state.workspace)
    assert config.expected_genesis_hash == state.genesis
    assert len(state.starts) == 1
    args, kwargs = state.starts[0]
    assert str(state.ledger) in args and "--reset" not in args
    assert args[args.index("--limit-blockstore-size") + 1] == "18446744073709551615"
    assert kwargs["start_new_session"] is True
    assert kwargs["cwd"] == state.workspace
    assert Path(kwargs["env"]["TMPDIR"]).is_relative_to(state.workspace)
    assert (state.directory / "validator.pid").read_text().strip() == "12345"
    assert [method for _, method, _ in state.calls].count("getSignatureStatuses") == 2


@pytest.mark.asyncio
async def test_generates_missing_wallet_on_new_ledger(local_chain, monkeypatch):
    state = local_chain
    payer = state.directory / "payer.json"
    payer.unlink()

    def keygen(path):
        path.write_text(json.dumps(list(bytes(state.payer))))
        path.chmod(0o600)

    monkeypatch.setattr(local_solana, "keygen", keygen)
    await local_solana.ensure_local_solana(state.workspace)
    assert payer.stat().st_mode & 0o777 == 0o600


@pytest.mark.asyncio
async def test_rejects_rpc_from_a_different_validator(local_chain):
    local_chain.identity = str(Keypair().pubkey())
    with pytest.raises(ValueError, match="validator identity"):
        await local_solana.ensure_local_solana(local_chain.workspace)


@pytest.mark.asyncio
async def test_refuses_changed_genesis_without_replacing_pinned_identity(local_chain):
    state = local_chain
    await local_solana.ensure_local_solana(state.workspace)
    original = (state.directory / "identity.json").read_bytes()
    state.genesis = "reset-genesis"
    with pytest.raises(ValueError, match="genesis"):
        await local_solana.ensure_local_solana(state.workspace)
    assert (state.directory / "identity.json").read_bytes() == original


@pytest.mark.asyncio
async def test_refuses_changed_ledger_files(local_chain):
    state = local_chain
    await local_solana.ensure_local_solana(state.workspace)
    (state.ledger / "genesis.bin").write_bytes(b"reset genesis")
    with pytest.raises(ValueError, match="ledger"):
        await local_solana.ensure_local_solana(state.workspace)


@pytest.mark.asyncio
async def test_existing_audit_history_prevents_wrong_cluster_adoption(local_chain):
    state = local_chain
    store = AuditStore(state.workspace / ".local/test-app/runs/old/audit/audit.sqlite3")
    store.create_run("old", "old-genesis", str(state.payer.pubkey()))
    store.close()
    with pytest.raises(ValueError, match="history"):
        await local_solana.ensure_local_solana(state.workspace)


@pytest.mark.asyncio
async def test_does_not_replace_lost_historical_wallet(local_chain):
    state = local_chain
    store = AuditStore(state.workspace / ".local/test-app/runs/old/audit/audit.sqlite3")
    store.create_run("old", state.genesis, str(state.payer.pubkey()))
    store.close()
    (state.directory / "payer.json").unlink()
    with pytest.raises(ValueError, match="Restore"):
        await local_solana.ensure_local_solana(state.workspace)


@pytest.mark.asyncio
async def test_does_not_adopt_replaced_historical_wallet(local_chain):
    state = local_chain
    store = AuditStore(state.workspace / ".local/test-app/runs/old/audit/audit.sqlite3")
    store.create_run("old", state.genesis, str(Keypair().pubkey()))
    store.close()
    with pytest.raises(ValueError, match="Restore"):
        await local_solana.ensure_local_solana(state.workspace)


@pytest.mark.asyncio
async def test_finalized_faucet_failure_is_an_error(local_chain):
    local_chain.balance = 0
    local_chain.faucet_error = "failed"
    with pytest.raises(RuntimeError, match="faucet"):
        await local_solana.ensure_local_solana(local_chain.workspace)


@pytest.mark.asyncio
async def test_faucet_confirmation_without_finality_times_out(local_chain, monkeypatch):
    local_chain.balance = 0
    local_chain.statuses = ["confirmed"]
    monkeypatch.setattr(local_solana, "SETUP_TIMEOUT", -1)
    with pytest.raises(RuntimeError, match="funding.*finalized"):
        await local_solana.ensure_local_solana(local_chain.workspace)


@pytest.mark.asyncio
async def test_cancelled_setup_does_not_start_or_fund(local_chain):
    stop = threading.Event()
    stop.set()
    with pytest.raises(asyncio.CancelledError):
        await local_solana.ensure_local_solana(local_chain.workspace, stop)
    assert not local_chain.starts and not local_chain.calls


@pytest.mark.asyncio
async def test_missing_binary_does_not_download(local_chain):
    local_chain.ready = False
    local_chain.binary.unlink()
    with pytest.raises(RuntimeError, match="binary.*missing"):
        await local_solana.ensure_local_solana(local_chain.workspace)
    assert not local_chain.starts


@pytest.mark.asyncio
async def test_concurrent_setup_starts_only_one_validator(local_chain):
    local_chain.ready = False
    await asyncio.gather(
        local_solana.ensure_local_solana(local_chain.workspace),
        local_solana.ensure_local_solana(local_chain.workspace),
    )
    assert len(local_chain.starts) == 1


@pytest.mark.asyncio
async def test_upgrades_old_pruning_policy_without_changing_identity(local_chain):
    state = local_chain
    state.arguments = [str(state.binary), "--ledger", str(state.ledger), "--quiet"]
    original_genesis = (state.ledger / "genesis.bin").read_bytes()
    original_payer = (state.directory / "payer.json").read_bytes()
    config = await local_solana.ensure_local_solana(state.workspace)
    assert state.exits == [12345]
    assert len(state.starts) == 1
    assert config.expected_genesis_hash == state.genesis
    assert (state.ledger / "genesis.bin").read_bytes() == original_genesis
    assert (state.directory / "payer.json").read_bytes() == original_payer
    assert "--reset" not in state.starts[0][0]


@pytest.mark.asyncio
async def test_refuses_reuse_when_retention_process_cannot_be_identified(
    local_chain, monkeypatch
):
    monkeypatch.setattr(local_solana, "_managed_validator", lambda *_: None)
    with pytest.raises(RuntimeError, match="retention"):
        await local_solana.ensure_local_solana(local_chain.workspace)
    assert not local_chain.starts and not local_chain.exits
