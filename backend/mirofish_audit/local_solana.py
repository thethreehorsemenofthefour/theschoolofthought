"""Start, fund, and identify the repository's persistent local validator."""

import asyncio
import hashlib
import json
import os
import sqlite3
import subprocess
import tempfile
import time
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import httpx
from solders.keypair import Keypair

from .cli import keygen
from .lease import AuditLease
from .solana import PROJECT_ROOT, AuditConfig, RpcError, SolanaClient

POLL_SECONDS = 0.25
SETUP_TIMEOUT = 90
# Agave v4.3.2's CLI has no cleanup-off switch; zero purges every eligible slot.
# https://github.com/anza-xyz/agave/blob/v4.3.2/ledger/src/blockstore/cleanup_service.rs
BLOCKSTORE_SHRED_LIMIT = (1 << 64) - 1


def _argument(arguments, name):
    for index, value in enumerate(arguments):
        if value.startswith(name + "="):
            return value.split("=", 1)[1]
        if value == name and index + 1 < len(arguments):
            return arguments[index + 1]
    return None


def _process_arguments(pid):
    try:
        process = Path(f"/proc/{pid}")
        if process.stat().st_uid != os.getuid():
            return []
        return [
            os.fsdecode(value)
            for value in (process / "cmdline").read_bytes().split(b"\0")
            if value
        ]
    except OSError:
        return []


def _managed_validator(directory, binary, ledger):
    try:
        recorded = [int((directory / "validator.pid").read_text())]
    except (OSError, ValueError):
        recorded = []
    candidates = recorded + [
        int(path.name)
        for path in Path("/proc").iterdir()
        if path.name.isdigit() and int(path.name) not in recorded
    ]
    for pid in candidates:
        arguments = _process_arguments(pid)
        if (
            arguments
            and arguments[0] == str(binary)
            and _argument(arguments, "--ledger") == str(ledger)
        ):
            return pid, arguments
    return None


async def _request_validator_exit(ledger, pid):
    # Native admin exit requests a fastboot snapshot before shutting down.
    # https://github.com/anza-xyz/agave/blob/v4.3.2/validator/src/admin_rpc_service.rs
    reader, writer = await asyncio.wait_for(
        asyncio.open_unix_connection(str(ledger / "admin.rpc")), 3
    )
    try:
        for identity, method in ((1, "pid"), (2, "exit")):
            writer.write(
                json.dumps(
                    {"jsonrpc": "2.0", "id": identity, "method": method, "params": []}
                ).encode()
                + b"\n"
            )
            await writer.drain()
            response = json.loads(await asyncio.wait_for(reader.readline(), 3))
            if (
                response.get("error")
                or response.get("id") != identity
                or (method == "pid" and response.get("result") != pid)
            ):
                raise RuntimeError(
                    "Local Solana admin identity does not match the owned validator"
                )
    finally:
        writer.close()
        await writer.wait_closed()


async def _launch_validator(workspace, binary, directory, ledger):
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise RuntimeError(
            "The project-local Solana validator binary is missing; no software was downloaded"
        )
    (workspace / ".local/tmp").mkdir(parents=True, exist_ok=True)
    (workspace / ".local/cache").mkdir(parents=True, exist_ok=True)
    with (directory / "validator-test-app.log").open("ab", buffering=0) as output:
        process = await asyncio.to_thread(
            subprocess.Popen,
            [
                str(binary),
                "--ledger",
                str(ledger),
                "--config",
                str(directory / "cli-config.yml"),
                "--bind-address",
                "127.0.0.1",
                "--rpc-port",
                "8899",
                "--limit-blockstore-size",
                str(BLOCKSTORE_SHRED_LIMIT),
                "--quiet",
            ],
            cwd=workspace,
            env={
                **os.environ,
                "TMPDIR": str(workspace / ".local/tmp"),
                "XDG_CACHE_HOME": str(workspace / ".local/cache"),
            },
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    (directory / "validator.pid").write_text(f"{process.pid}\n")
    return process


def _cancelled(stop):
    if stop is not None and stop.is_set():
        raise asyncio.CancelledError


async def _pause(stop, deadline, message):
    _cancelled(stop)
    if time.monotonic() >= deadline:
        raise RuntimeError(message)
    await asyncio.sleep(POLL_SECONDS)


def _history(workspace):
    known = set()
    for root in (
        workspace / ".local/test-app/runs",
        workspace / "backend/uploads/simulations",
    ):
        for path in root.glob("*/audit/audit.sqlite3"):
            if not path.resolve().is_relative_to(workspace):
                continue
            try:
                with closing(
                    sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
                ) as db:
                    known.update(
                        db.execute("SELECT DISTINCT genesis_hash,signer FROM runs")
                    )
            except sqlite3.Error as exc:
                raise RuntimeError(
                    "Cannot read existing audit history to identify local Solana"
                ) from exc
    return known


def _save_identity(path, value):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", dir=path.parent, delete=False
        ) as output:
            temporary = Path(output.name)
            json.dump(value, output)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


async def ensure_local_solana(workspace=PROJECT_ROOT, stop=None):
    """Return a ready fixed-loopback config, preserving ledger and signer identity.

    ``stop`` may be a threading.Event or asyncio.Event. No downloads or external
    RPCs are used; a missing native binary is an explicit local setup error.
    """
    _cancelled(stop)
    workspace = Path(workspace).resolve()
    directory = (workspace / ".local/solana").resolve()
    binary = (
        workspace / ".local/tools/solana-release/bin/solana-test-validator"
    ).resolve()
    ledger = directory / "ledger"
    payer = directory / "payer.json"
    identity_path = directory / "identity.json"
    genesis_path = ledger / "genesis.bin"
    validator_key = ledger / "validator-keypair.json"
    if any(
        not path.resolve().is_relative_to(workspace)
        for path in (directory, binary, ledger, payer)
    ):
        raise ValueError("Local Solana files must stay inside this repository")
    directory.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + SETUP_TIMEOUT
    lease = AuditLease(directory / "startup.lock")
    while True:
        _cancelled(stop)
        try:
            lease.acquire()
            break
        except RuntimeError:
            await _pause(
                stop, deadline, "Another local Solana setup has not finished yet"
            )
    try:
        pinned = json.loads(identity_path.read_text()) if identity_path.exists() else {}
        if identity_path.exists() and (
            not isinstance(pinned, dict)
            or not all(
                isinstance(pinned.get(key), str) and pinned[key]
                for key in (
                    "genesis_hash",
                    "genesis_file_sha256",
                    "validator_identity",
                    "signer",
                )
            )
        ):
            raise ValueError(
                "The pinned local Solana identity cannot be read; restore its identity file"
            )
        if pinned and (
            not genesis_path.exists()
            or hashlib.sha256(genesis_path.read_bytes()).hexdigest()
            != pinned.get("genesis_file_sha256")
        ):
            raise ValueError(
                "The pinned local ledger changed or is missing; restore the original ledger"
            )
        if pinned and not payer.exists():
            raise ValueError(
                "Restore the original local Solana signer; it will not be replaced"
            )
        config = AuditConfig(keypair_path=payer)
        async with httpx.AsyncClient(timeout=2, trust_env=False) as transport:
            client = SolanaClient(config, http=transport)

            async def ready():
                try:
                    return await client.rpc("getGenesisHash")
                except RpcError:
                    return None

            async def start_validator():
                process = await _launch_validator(workspace, binary, directory, ledger)
                while (genesis := await ready()) is None:
                    if process.poll() is not None:
                        raise RuntimeError(
                            "Local Solana stopped during startup; inspect .local/solana/validator-test-app.log"
                        )
                    await _pause(
                        stop,
                        deadline,
                        "Local Solana has not started; inspect .local/solana/validator-test-app.log",
                    )
                return genesis

            genesis = await ready()
            if genesis is None:
                genesis = await start_validator()
            _cancelled(stop)
            if not isinstance(genesis, str) or not genesis:
                raise ValueError("The local validator returned an invalid genesis hash")
            if pinned and genesis != pinned.get("genesis_hash"):
                raise ValueError(
                    "The local Solana genesis changed; restore the original ledger"
                )
            if not genesis_path.is_file() or not validator_key.is_file():
                raise ValueError(
                    "The RPC is not associated with this repository's local validator ledger"
                )
            validator_identity = str(
                Keypair.from_bytes(
                    bytes(json.loads(validator_key.read_text()))
                ).pubkey()
            )
            reported_identity = (await client.rpc("getIdentity")).get("identity")
            if reported_identity != validator_identity or (
                pinned and reported_identity != pinned.get("validator_identity")
            ):
                raise ValueError(
                    "The RPC validator identity does not match this repository's ledger"
                )
            history = _history(workspace)
            if not payer.exists():
                if any(recorded_genesis == genesis for recorded_genesis, _ in history):
                    raise ValueError(
                        "Restore the original local Solana signer used by existing audit history"
                    )
                keygen(payer)
            payer.chmod(0o600)
            signer = str(client.keypair.pubkey())
            if pinned and signer != pinned.get("signer"):
                raise ValueError(
                    "Restore the original local Solana signer; the payer changed"
                )
            known_signers = {
                recorded_signer
                for recorded_genesis, recorded_signer in history
                if recorded_genesis == genesis
            }
            if known_signers and signer not in known_signers:
                raise ValueError(
                    "Restore the original local Solana signer used by existing audit history"
                )
            known_clusters = {
                recorded_genesis
                for recorded_genesis, recorded_signer in history
                if recorded_signer == signer
            }
            if known_clusters and genesis not in known_clusters:
                raise ValueError(
                    "Local Solana genesis does not match existing audit history"
                )
            managed = _managed_validator(directory, binary, ledger)
            if managed is None:
                raise RuntimeError(
                    "Cannot verify local Solana retention for the running process; use scripts/start_local_solana.sh"
                )
            pid, arguments = managed
            if _argument(arguments, "--limit-blockstore-size") != str(
                BLOCKSTORE_SHRED_LIMIT
            ):
                if _process_arguments(pid) != arguments:
                    raise RuntimeError(
                        "Local Solana process changed while checking retention"
                    )
                await _request_validator_exit(ledger, pid)
                while _process_arguments(pid) == arguments:
                    await _pause(
                        stop,
                        deadline,
                        "Local Solana has not stopped for its retention upgrade",
                    )
                resumed_genesis = await start_validator()
                if (
                    resumed_genesis != genesis
                    or (await client.rpc("getIdentity")).get("identity")
                    != validator_identity
                ):
                    raise ValueError(
                        "The local Solana identity changed during its retention upgrade"
                    )
            balance = await client.rpc(
                "getBalance", [signer, {"commitment": "finalized"}]
            )
            if balance["value"] < 5_000_000:
                _cancelled(stop)
                signature = await client.rpc("requestAirdrop", [signer, 1_000_000_000])
                while True:
                    _cancelled(stop)
                    status = (
                        await client.rpc(
                            "getSignatureStatuses",
                            [[signature], {"searchTransactionHistory": True}],
                        )
                    )["value"][0]
                    if status and status.get("err") is not None:
                        raise RuntimeError("The local Solana faucet transaction failed")
                    if status and status.get("confirmationStatus") == "finalized":
                        break
                    await _pause(
                        stop,
                        deadline,
                        "Local Solana faucet funding has not finalized yet",
                    )
            config = replace(config, expected_genesis_hash=genesis)
            client.config = config
            await client.preflight()
            _save_identity(
                identity_path,
                {
                    "genesis_hash": genesis,
                    "blockstore_shred_limit": str(BLOCKSTORE_SHRED_LIMIT),
                    "validator_identity": validator_identity,
                    "signer": signer,
                    "genesis_file_sha256": hashlib.sha256(
                        genesis_path.read_bytes()
                    ).hexdigest(),
                },
            )
            return config
    finally:
        lease.release()
