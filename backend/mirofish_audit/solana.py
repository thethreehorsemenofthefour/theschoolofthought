"""Small async Solana RPC transport and crash-safe Memo publisher."""

import asyncio
import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.transaction import Transaction, VersionedTransaction

from . import merkle
from .codec import PREFIX, decode_batch
from .lease import AuditLease
from .records import digest
from .store import ANCHOR_MODES, AuditStore

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MEMO_PROGRAM = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"


@dataclass(frozen=True)
class AuditConfig:
    rpc_url: str = "http://127.0.0.1:8899"
    keypair_path: Path = PROJECT_ROOT / ".local/solana/payer.json"
    expected_genesis_hash: str | None = None
    poll_seconds: float = 2.0
    max_in_flight: int = 4
    # "merkle": one small root memo per batch (fast). "full": every record on chain.
    anchor_mode: str = "merkle"

    @classmethod
    def from_env(cls):
        path = Path(os.environ.get("SOLANA_KEYPAIR_PATH", ".local/solana/payer.json"))
        try:
            in_flight = int(os.environ.get("SOLANA_MAX_IN_FLIGHT", cls.max_in_flight))
        except ValueError as exc:
            raise ValueError("SOLANA_MAX_IN_FLIGHT must be a whole number") from exc
        config = cls(
            rpc_url=os.environ.get("SOLANA_RPC_URL", cls.rpc_url),
            keypair_path=path if path.is_absolute() else PROJECT_ROOT / path,
            expected_genesis_hash=os.environ.get("SOLANA_EXPECTED_GENESIS_HASH")
            or None,
            max_in_flight=in_flight,
            anchor_mode=os.environ.get("MIROFISH_AUDIT_ANCHOR", cls.anchor_mode).lower(),
        )
        if urlparse(config.rpc_url).scheme not in ("http", "https"):
            raise ValueError("SOLANA_RPC_URL must be an HTTP(S) URL")
        if config.anchor_mode not in ANCHOR_MODES:
            raise ValueError("MIROFISH_AUDIT_ANCHOR must be merkle or full")
        if config.max_in_flight < 1:
            raise ValueError("SOLANA_MAX_IN_FLIGHT must be at least 1")
        if os.environ.get("SOLANA_COMMITMENT", "finalized") != "finalized":
            raise ValueError("Decision auditing requires SOLANA_COMMITMENT=finalized")
        return config


def enabled() -> bool:
    value = os.environ.get("MIROFISH_AUDIT_ENABLED", "true").lower()
    if value not in ("true", "false"):
        raise ValueError("MIROFISH_AUDIT_ENABLED must be true or false")
    return value == "true"


class RpcError(RuntimeError):
    pass


class SolanaClient:
    def __init__(self, config: AuditConfig, *, http: httpx.AsyncClient | None = None):
        self.config = config
        self.http = http or httpx.AsyncClient(timeout=15)
        self._owns_http = http is None
        self._keypair = None

    @property
    def keypair(self):
        if self._keypair is None:
            try:
                self._keypair = Keypair.from_bytes(
                    bytes(json.loads(self.config.keypair_path.read_text()))
                )
            except (OSError, ValueError, TypeError) as exc:
                raise ValueError(
                    "SOLANA_KEYPAIR_PATH must identify a readable Solana JSON keypair"
                ) from exc
        return self._keypair

    async def close(self):
        if self._owns_http:
            await self.http.aclose()

    async def rpc(self, method: str, params: list | None = None):
        try:
            response = await self.http.post(
                self.config.rpc_url,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": method,
                    "params": params or [],
                },
            )
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Do not put credential-bearing RPC URLs into status files or logs.
            raise RpcError(f"Solana {method} request unavailable") from exc
        if body.get("error"):
            code = body["error"].get("code", "unknown")
            raise RpcError(f"Solana {method} rejected request (code {code})")
        if "result" not in body:
            raise RpcError(f"Solana {method} returned no result")
        return body["result"]

    async def preflight(self) -> tuple[str, str]:
        signer = str(self.keypair.pubkey())
        genesis = await self.rpc("getGenesisHash")
        if (
            self.config.expected_genesis_hash
            and genesis != self.config.expected_genesis_hash
        ):
            raise ValueError(
                "Solana cluster does not match SOLANA_EXPECTED_GENESIS_HASH"
            )
        program = await self.rpc(
            "getAccountInfo",
            [MEMO_PROGRAM, {"encoding": "base64", "commitment": "finalized"}],
        )
        if not (program.get("value") or {}).get("executable"):
            raise ValueError(
                "The configured cluster must have the executable SPL Memo program"
            )
        balance = await self.rpc("getBalance", [signer, {"commitment": "finalized"}])
        if balance["value"] < 5000:
            raise ValueError("Solana audit signer needs test SOL for transaction fees")
        return genesis, signer

    def sign(self, memos: list[str], blockhash: str) -> bytes:
        payer = self.keypair.pubkey()
        instructions = [
            Instruction(
                Pubkey.from_string(MEMO_PROGRAM),
                memo.encode("ascii"),
                [AccountMeta(payer, True, False)],
            )
            for memo in memos
        ]
        tx = Transaction.new_signed_with_payer(
            instructions, payer, [self.keypair], Hash.from_string(blockhash)
        )
        wire = bytes(tx)
        if len(wire) > 1232:
            raise ValueError("Memo transaction exceeds the legacy wire size limit")
        return wire


class MemoPublisher:
    def __init__(self, store: AuditStore, run_id: str, client: SolanaClient):
        self.store, self.run_id, self.client = store, run_id, client

    async def check_identity(self):
        run = self.store.run(self.run_id)
        genesis = await self.client.rpc("getGenesisHash")
        if (
            genesis != run["genesis_hash"]
            or str(self.client.keypair.pubkey()) != run["signer"]
        ):
            raise ValueError("Recovery requires the original Solana cluster and signer")

    async def _sign_pending(self):
        signing_identity_checked = False
        with self.store.connect() as db:
            active = db.execute(
                "SELECT COUNT(*) FROM transactions WHERE run_id=? AND state IN ('signed','submitted')",
                (self.run_id,),
            ).fetchone()[0]
        for _ in range(max(0, self.client.config.max_in_flight - active)):
            with self.store.connect() as db:
                parts = db.execute(
                    """SELECT p.* FROM parts p JOIN batches b ON b.batch_id=p.batch_id
                    WHERE b.run_id=? AND p.transaction_id IS NULL ORDER BY b.first_sequence,p.part_num LIMIT 2""",
                    (self.run_id,),
                ).fetchall()
            if not parts:
                break
            if not signing_identity_checked:
                await self.check_identity()
                signing_identity_checked = True
            context = await self.client.rpc(
                "getLatestBlockhash", [{"commitment": "confirmed"}]
            )
            blockhash = context["value"]
            wire = self.client.sign([p["memo"] for p in parts], blockhash["blockhash"])
            signature = str(Transaction.from_bytes(wire).signatures[0])
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                cursor = db.execute(
                    "INSERT INTO transactions(run_id,wire,signature,last_valid_height,first_slot) VALUES (?,?,?,?,?)",
                    (
                        self.run_id,
                        wire,
                        signature,
                        blockhash["lastValidBlockHeight"],
                        context["context"]["slot"],
                    ),
                )
                for part in parts:
                    db.execute(
                        "UPDATE parts SET transaction_id=? WHERE batch_id=? AND part_num=?",
                        (cursor.lastrowid, part["batch_id"], part["part_num"]),
                    )

    async def _reconcile(self):
        with self.store.connect() as db:
            rows = db.execute(
                "SELECT * FROM transactions WHERE run_id=? AND state IN ('signed','submitted')",
                (self.run_id,),
            ).fetchall()
        if not rows:
            self._settle_batches()
            return
        statuses = (
            await self.client.rpc(
                "getSignatureStatuses",
                [[r["signature"] for r in rows], {"searchTransactionHistory": True}],
            )
        )["value"]
        height = None
        for row, status in zip(rows, statuses, strict=True):
            if status and status.get("confirmationStatus") == "finalized":
                with self.store.connect() as db:
                    if status.get("err") is None:
                        db.execute(
                            "UPDATE transactions SET state='finalized',slot=?,error=NULL WHERE transaction_id=?",
                            (status["slot"], row["transaction_id"]),
                        )
                    else:
                        db.execute(
                            "UPDATE transactions SET state='failed',error=? WHERE transaction_id=?",
                            ("Finalized transaction failed", row["transaction_id"]),
                        )
                        db.execute(
                            "UPDATE parts SET transaction_id=NULL WHERE transaction_id=?",
                            (row["transaction_id"],),
                        )
                continue
            if status is not None:
                # A processed/confirmed transaction is already on the ledger.
                # Re-sending it triggers AlreadyProcessed preflight failures
                # and needless retry backoff while we wait for finality.
                continue
            if status is None:
                if height is None:
                    height = await self.client.rpc(
                        "getBlockHeight", [{"commitment": "finalized"}]
                    )
                if height > row["last_valid_height"]:
                    # Recheck history after expiry: an ambiguous send may have landed.
                    check = (
                        await self.client.rpc(
                            "getSignatureStatuses",
                            [[row["signature"]], {"searchTransactionHistory": True}],
                        )
                    )["value"][0]
                    if check is None:
                        first_available = await self.client.rpc(
                            "getFirstAvailableBlock"
                        )
                        if not row["first_slot"] or first_available > row["first_slot"]:
                            raise RpcError(
                                "Required transaction history is unavailable; use an archival RPC on the original cluster"
                            )
                        with self.store.connect() as db:
                            db.execute(
                                "UPDATE transactions SET state='expired' WHERE transaction_id=?",
                                (row["transaction_id"],),
                            )
                            db.execute(
                                "UPDATE parts SET transaction_id=NULL WHERE transaction_id=?",
                                (row["transaction_id"],),
                            )
                    continue
            await self.client.rpc(
                "sendTransaction",
                [
                    base64.b64encode(row["wire"]).decode(),
                    {
                        "encoding": "base64",
                        "skipPreflight": False,
                        "preflightCommitment": "confirmed",
                        "maxRetries": 0,
                    },
                ],
            )
            with self.store.connect() as db:
                db.execute(
                    "UPDATE transactions SET state='submitted' WHERE transaction_id=?",
                    (row["transaction_id"],),
                )
        self._settle_batches()

    def _settle_batches(self):
        # A crash can occur after committing a transaction receipt and before
        # updating its batch. Recovery must settle even with no active wire.
        with self.store.connect() as db:
            db.execute(
                """UPDATE batches SET state='finalized' WHERE run_id=? AND NOT EXISTS (
                SELECT 1 FROM parts p LEFT JOIN transactions t ON t.transaction_id=p.transaction_id
                WHERE p.batch_id=batches.batch_id AND (t.state IS NULL OR t.state!='finalized'))""",
                (self.run_id,),
            )

    async def flush(self, stop: asyncio.Event | None = None):
        with AuditLease(self.store.path.with_suffix(".publication.lock")):
            await self._flush(stop)

    async def _flush(self, stop: asyncio.Event | None = None):
        while self.store.prepare_batch(
            self.run_id, mode=self.client.config.anchor_mode
        ):
            pass
        delay = self.client.config.poll_seconds
        self.store.set_status(self.run_id, "waiting_for_finality")
        identity_checked = False
        while self.store.status(self.run_id)["pending_records"]:
            if stop and stop.is_set():
                self.store.set_status(
                    self.run_id,
                    "interrupted",
                    "Publication interrupted; records remain recoverable",
                )
                raise asyncio.CancelledError
            try:
                if not identity_checked:
                    await self.check_identity()
                    identity_checked = True
                await self._sign_pending()
                await self._reconcile()
                self.store.set_status(self.run_id, "waiting_for_finality")
                delay = self.client.config.poll_seconds
            except RpcError as exc:
                identity_checked = False
                self.store.set_status(self.run_id, "waiting_for_finality", str(exc))
                delay = min(max(delay * 2, 1), 30)
            if self.store.status(self.run_id)["pending_records"]:
                if stop:
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=delay)
                    except TimeoutError:
                        pass
                else:
                    await asyncio.sleep(delay)
        self.store.set_status(self.run_id, "running")


async def _signed_memos(client: SolanaClient, run: dict, signatures, prefix: str):
    """Fetch finalized transactions and return their run-signed memos with ``prefix``.

    Returns ``(memos, problem)``; ``problem`` is a status dict when something is wrong.
    """
    memos = []
    if await client.rpc("getGenesisHash") != run["genesis_hash"]:
        return None, {"status": "mismatch", "reason": "Wrong Solana cluster"}
    for signature in signatures:
        result = await client.rpc(
            "getTransaction",
            [
                signature,
                {
                    "encoding": "base64",
                    "commitment": "finalized",
                    "maxSupportedTransactionVersion": 0,
                },
            ],
        )
        if result is None:
            return None, {
                "status": "unavailable",
                "reason": "Finalized transaction history is unavailable",
            }
        tx = VersionedTransaction.from_bytes(base64.b64decode(result["transaction"][0]))
        if (
            result["meta"]["err"] is not None
            or str(tx.signatures[0]) != signature
            or not all(tx.verify_with_results())
            or str(tx.message.account_keys[0]) != run["signer"]
        ):
            return None, {
                "status": "mismatch",
                "reason": "Transaction signature or outcome mismatch",
            }
        for instruction in tx.message.instructions:
            if str(tx.message.account_keys[instruction.program_id_index]) == MEMO_PROGRAM:
                memo = bytes(instruction.data).decode("ascii")
                if memo.startswith(prefix):
                    if 0 not in instruction.accounts:
                        return None, {
                            "status": "mismatch",
                            "reason": "Memo is missing the run signer",
                        }
                    memos.append(memo)
    return memos, None


async def _verify_merkle(store, run, event_id, batch, parts, client) -> dict:
    ids = store.batch_event_ids(batch["batch_id"])
    steps = merkle.proof(ids, ids.index(event_id))
    if merkle.root(ids) != batch["root"] or not merkle.verify(
        event_id, steps, batch["root"]
    ):
        return {
            "status": "mismatch",
            "reason": "Local Merkle tree does not match the anchored root",
        }
    signatures = list(dict.fromkeys(p["signature"] for p in parts))
    memos, problem = await _signed_memos(
        client, run, signatures, f"{merkle.PREFIX}:{batch['root']}:"
    )
    if problem:
        return problem
    if not memos or merkle.parse_memo(memos[0])["count"] != len(ids):
        return {"status": "mismatch", "reason": "No matching Merkle root on chain"}
    return {
        "status": "verified",
        "event_id": event_id,
        "commitment": "finalized",
        "mode": "merkle",
        "root": batch["root"],
        "leaf_index": ids.index(event_id),
        "leaf_count": len(ids),
        "proof": steps,
        "signatures": signatures,
    }


async def verify_event(
    store: AuditStore, run_id: str, event_id: str, client: SolanaClient
) -> dict:
    event = store.event(run_id, event_id)
    if event is None:
        return {"status": "not_found"}
    content = dict(event)
    content.pop("event_id")
    if digest(content) != event_id:
        return {"status": "mismatch", "reason": "Local event hash does not match"}
    batch_row = store.batch_of(event_id)
    if batch_row and batch_row.get("mode") == "merkle":
        with store.connect() as db:
            parts = db.execute(
                """SELECT p.part_num,t.signature,t.state FROM parts p
                LEFT JOIN transactions t ON t.transaction_id=p.transaction_id
                WHERE p.batch_id=? ORDER BY p.part_num""",
                (batch_row["batch_id"],),
            ).fetchall()
        if not parts or any(p["state"] != "finalized" for p in parts):
            return {"status": "pending"}
        try:
            return await _verify_merkle(
                store, store.run(run_id), event_id, batch_row, parts, client
            )
        except RpcError as exc:
            return {"status": "unavailable", "reason": str(exc)}
        except (ValueError, KeyError, TypeError, IndexError):
            return {"status": "mismatch", "reason": "Invalid transaction or Memo encoding"}
    with store.connect() as db:
        batch = db.execute(
            "SELECT batch_id FROM event_batches WHERE event_id=?", (event_id,)
        ).fetchone()
        parts = (
            db.execute(
                """SELECT p.part_num,t.signature,t.state FROM parts p
            LEFT JOIN transactions t ON t.transaction_id=p.transaction_id
            WHERE p.batch_id=? ORDER BY p.part_num""",
                (batch[0],),
            ).fetchall()
            if batch
            else []
        )
    if not parts or any(p["state"] != "finalized" for p in parts):
        return {"status": "pending"}
    run = store.run(run_id)
    memos = []
    try:
        if await client.rpc("getGenesisHash") != run["genesis_hash"]:
            return {"status": "mismatch", "reason": "Wrong Solana cluster"}
        for signature in dict.fromkeys(p["signature"] for p in parts):
            result = await client.rpc(
                "getTransaction",
                [
                    signature,
                    {
                        "encoding": "base64",
                        "commitment": "finalized",
                        "maxSupportedTransactionVersion": 0,
                    },
                ],
            )
            if result is None:
                return {
                    "status": "unavailable",
                    "reason": "Finalized transaction history is unavailable",
                }
            tx = VersionedTransaction.from_bytes(
                base64.b64decode(result["transaction"][0])
            )
            if (
                result["meta"]["err"] is not None
                or str(tx.signatures[0]) != signature
                or not all(tx.verify_with_results())
                or str(tx.message.account_keys[0]) != run["signer"]
            ):
                return {
                    "status": "mismatch",
                    "reason": "Transaction signature or outcome mismatch",
                }
            for instruction in tx.message.instructions:
                if (
                    str(tx.message.account_keys[instruction.program_id_index])
                    == MEMO_PROGRAM
                ):
                    memo = bytes(instruction.data).decode("ascii")
                    if memo.startswith(f"{PREFIX}:{batch[0]}:"):
                        if 0 not in instruction.accounts:
                            return {
                                "status": "mismatch",
                                "reason": "Memo is missing the run signer",
                            }
                        memos.append(memo)
        records = decode_batch(memos)
        on_chain = next((r for r in records if r.get("event_id") == event_id), None)
        if on_chain != event:
            return {
                "status": "mismatch",
                "reason": "On-chain record differs from the local record",
            }
    except RpcError as exc:
        return {"status": "unavailable", "reason": str(exc)}
    except (ValueError, KeyError, TypeError, StopIteration):
        return {"status": "mismatch", "reason": "Invalid transaction or Memo encoding"}
    return {
        "status": "verified",
        "event_id": event_id,
        "commitment": "finalized",
        "mode": "full",
        "signatures": list(dict.fromkeys(p["signature"] for p in parts)),
    }


async def verify_record(store: AuditStore, run_id: str, record, client: SolanaClient) -> dict:
    """Check a record someone pasted in, which may have been edited."""
    if not isinstance(record, dict) or not isinstance(record.get("event_id"), str):
        return {"status": "mismatch", "reason": "This is not an audit record"}
    content = dict(record)
    claimed = content.pop("event_id")
    try:
        recomputed = digest(content)
    except (TypeError, ValueError):
        return {"status": "mismatch", "reason": "The record is not valid canonical JSON"}
    if recomputed != claimed:
        return {
            "status": "mismatch",
            "reason": "The record was changed: its content no longer matches its event_id",
            "claimed_event_id": claimed,
            "recomputed_event_id": recomputed,
        }
    if store.event(run_id, claimed) is None:
        return {"status": "mismatch", "reason": "No anchored record has this event_id"}
    return await verify_event(store, run_id, claimed, client)
