"""SQLite outbox shared by the producer, publication worker, and read APIs."""

import json
import sqlite3
import uuid
import weakref
from contextlib import contextmanager
from pathlib import Path

from . import merkle
from .codec import MAX_BATCH_BYTES, encode_batch
from .reasoning import sha256_text
from .records import canonical, digest, utc_now

ANCHOR_MODES = ("merkle", "full")
MAX_MERKLE_BATCH = 10_000


class AuditStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY, simulation_id TEXT NOT NULL,
                    created_at TEXT NOT NULL, genesis_hash TEXT NOT NULL,
                    signer TEXT NOT NULL, status TEXT NOT NULL, error TEXT);
                CREATE TABLE IF NOT EXISTS events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL, run_id TEXT NOT NULL,
                    platform TEXT NOT NULL, round_num INTEGER NOT NULL,
                    agent_id INTEGER, kind TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS event_stream ON events(run_id,platform,agent_id,sequence);
                CREATE INDEX IF NOT EXISTS event_run_sequence ON events(run_id,sequence);
                CREATE TABLE IF NOT EXISTS graph_nodes (
                    node_id TEXT PRIMARY KEY, run_id TEXT NOT NULL,
                    created_sequence INTEGER NOT NULL, payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS graph_run_sequence ON graph_nodes(run_id,created_sequence);
                CREATE TABLE IF NOT EXISTS batches (
                    batch_id TEXT PRIMARY KEY, run_id TEXT NOT NULL,
                    first_sequence INTEGER NOT NULL, last_sequence INTEGER NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending');
                CREATE TABLE IF NOT EXISTS event_batches (
                    event_id TEXT PRIMARY KEY, batch_id TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS parts (
                    batch_id TEXT NOT NULL, part_num INTEGER NOT NULL,
                    memo TEXT NOT NULL, transaction_id INTEGER,
                    PRIMARY KEY(batch_id,part_num));
                CREATE TABLE IF NOT EXISTS transactions (
                    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL, wire BLOB NOT NULL, signature TEXT NOT NULL UNIQUE,
                    last_valid_height INTEGER NOT NULL, state TEXT NOT NULL DEFAULT 'signed',
                    slot INTEGER, error TEXT, first_slot INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS transaction_run_state ON transactions(run_id,state);
                CREATE TABLE IF NOT EXISTS reasoning (
                    sha256 TEXT PRIMARY KEY, run_id TEXT NOT NULL, source TEXT,
                    text TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TRIGGER IF NOT EXISTS immutable_events_update
                    BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'immutable event'); END;
                CREATE TRIGGER IF NOT EXISTS immutable_events_delete
                    BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'immutable event'); END;
            """)
            if "first_slot" not in {
                row[1] for row in db.execute("PRAGMA table_info(transactions)")
            }:
                db.execute("BEGIN IMMEDIATE")
                if "first_slot" not in {
                    row[1] for row in db.execute("PRAGMA table_info(transactions)")
                }:
                    db.execute(
                        "ALTER TABLE transactions ADD COLUMN first_slot INTEGER NOT NULL DEFAULT 0"
                    )
            # Older audit databases predate Merkle anchoring.
            batch_columns = {row[1] for row in db.execute("PRAGMA table_info(batches)")}
            if "mode" not in batch_columns:
                db.execute(
                    "ALTER TABLE batches ADD COLUMN mode TEXT NOT NULL DEFAULT 'full'"
                )
            if "root" not in batch_columns:
                db.execute("ALTER TABLE batches ADD COLUMN root TEXT")
        # Keep the WAL open between short transactions. Otherwise closing the
        # last connection checkpoints the database after every agent event.
        # Each write still uses its own FULL-synchronous committed transaction.
        keeper = sqlite3.connect(self.path, check_same_thread=False)
        keeper.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        self._close_keeper = weakref.finalize(self, keeper.close)

    def close(self):
        self._close_keeper()

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA temp_store=MEMORY")
        try:
            with db:
                yield db
        finally:
            db.close()

    def create_run(self, simulation_id: str, genesis_hash: str, signer: str) -> str:
        run_id = str(uuid.uuid4())
        with self.connect() as db:
            db.execute(
                "INSERT INTO runs VALUES (?,?,?,?,?,'running',NULL)",
                (run_id, simulation_id, utc_now(), genesis_hash, signer),
            )
        return run_id

    def run(self, run_id: str | None = None) -> dict | None:
        with self.connect() as db:
            row = (
                db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
                if run_id
                else db.execute(
                    "SELECT * FROM runs ORDER BY rowid DESC LIMIT 1"
                ).fetchone()
            )
        return dict(row) if row else None

    def runs(self) -> list[dict]:
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM runs ORDER BY rowid DESC")]

    def set_status(self, run_id: str, status: str, error: str | None = None):
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET status=?,error=? WHERE run_id=?",
                (status, error, run_id),
            )

    def append(
        self,
        run_id: str,
        kind: str,
        *,
        platform="system",
        round_num=-1,
        agent_id=None,
        **fields,
    ) -> dict:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute(
                "SELECT 1 FROM runs WHERE run_id=?", (run_id,)
            ).fetchone():
                raise ValueError("unknown audit run")
            previous = db.execute(
                "SELECT event_id FROM events WHERE run_id=? AND platform=? AND agent_id IS ? ORDER BY sequence DESC LIMIT 1",
                (run_id, platform, agent_id),
            ).fetchone()
            sequence = db.execute(
                "SELECT COALESCE(MAX(sequence),0)+1 FROM events"
            ).fetchone()[0]
            record = dict(
                fields,
                schema_version=1,
                run_id=run_id,
                kind=kind,
                platform=platform,
                round_num=round_num,
                agent_id=agent_id,
                sequence=sequence,
                timestamp=utc_now(),
                previous_id=previous[0] if previous else None,
            )
            record["event_id"] = digest(record)
            payload = canonical(record).decode()
            if len(payload.encode()) > 1024 * 1024:
                raise ValueError(
                    "Audit event exceeds the 1 MiB limit; split the content before recording"
                )
            db.execute(
                "INSERT INTO events VALUES (?,?,?,?,?,?,?,?)",
                (
                    sequence,
                    record["event_id"],
                    run_id,
                    platform,
                    round_num,
                    agent_id,
                    kind,
                    payload,
                ),
            )
            nodes = []
            if agent_id is not None:
                nodes.append(
                    {
                        "id": f"agent:{run_id}:{platform}:{agent_id}",
                        "type": "agent",
                        "agent_id": agent_id,
                        "platform": platform,
                        "entity_uuid": fields.get("entity_uuid"),
                    }
                )
            if kind == "swarm_spawn":
                nodes.extend(
                    {
                        "id": f"agent:{run_id}:{platform}:{member['agent_id']}",
                        "type": "agent",
                        "agent_id": member["agent_id"],
                        "platform": platform,
                        "entity_uuid": member.get("entity_uuid"),
                        **{
                            key: member[key]
                            for key in ("name", "role")
                            if key in member
                        },
                    }
                    for member in fields.get("agents", [])
                )
            for ref in record.get("source_references", []):
                nodes.append(
                    {
                        "id": f"{ref['kind']}:{run_id}:{ref['platform']}:{ref['id']}",
                        "type": ref["kind"],
                        "platform": ref["platform"],
                        "source_id": ref["id"],
                    }
                )
            result = fields.get("result", {})
            for key, node_kind in (
                ("post_id", "post"),
                ("new_post_id", "post"),
                ("comment_id", "comment"),
            ):
                if isinstance(result, dict) and result.get(key) is not None:
                    nodes.append(
                        {
                            "id": f"{node_kind}:{run_id}:{platform}:{result[key]}",
                            "type": node_kind,
                            "platform": platform,
                            "source_id": str(result[key]),
                        }
                    )
            db.executemany(
                """INSERT INTO graph_nodes VALUES (?,?,?,?) ON CONFLICT(node_id) DO UPDATE
                   SET payload=json_patch(graph_nodes.payload,excluded.payload)
                   WHERE json_extract(excluded.payload,'$.entity_uuid') IS NOT NULL""",
                [
                    (node["id"], run_id, sequence, canonical(node).decode())
                    for node in nodes
                ],
            )
        return record

    def events(
        self,
        run_id: str,
        *,
        cursor=0,
        limit=100,
        agent_id=None,
        platform=None,
        round_num=None,
        kind=None,
    ) -> list[dict]:
        sql = "SELECT payload FROM events WHERE run_id=? AND sequence>?"
        params = [run_id, cursor]
        for column, value in (
            ("agent_id", agent_id),
            ("platform", platform),
            ("round_num", round_num),
            ("kind", kind),
        ):
            if value is not None:
                sql += f" AND {column}=?"
                params.append(value)
        sql += " ORDER BY sequence LIMIT ?"
        params.append(limit)
        with self.connect() as db:
            return [json.loads(r[0]) for r in db.execute(sql, params)]

    def iterate(self, run_id: str, *, through: int | None = None):
        cursor = 0
        while records := self.events(run_id, cursor=cursor, limit=500):
            for record in records:
                if through is not None and record["sequence"] > through:
                    return
                yield record
            cursor = records[-1]["sequence"]

    def event(self, run_id: str, event_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT payload FROM events WHERE event_id=? AND run_id=?",
                (event_id, run_id),
            ).fetchone()
        return json.loads(row[0]) if row else None

    # Exposed model reasoning stays local; decision records carry only its hash.
    def save_reasoning(self, run_id: str, text: str, source: str | None) -> str:
        sha = sha256_text(text)
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO reasoning VALUES (?,?,?,?,?)",
                (sha, run_id, source, text, utc_now()),
            )
        return sha

    def reasoning(self, sha: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM reasoning WHERE sha256=?", (sha,)).fetchone()
        return dict(row) if row else None

    def prepare_batch(self, run_id: str, mode: str = "full") -> bool:
        """Batch unpublished events. ``merkle``: one root memo; ``full``: every record."""
        if mode not in ANCHOR_MODES:
            raise ValueError(f"anchor mode must be one of {ANCHOR_MODES}")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                """SELECT e.payload FROM events e LEFT JOIN event_batches b
                ON e.event_id=b.event_id WHERE e.run_id=? AND b.event_id IS NULL
                ORDER BY e.sequence LIMIT ?""",
                (run_id, MAX_MERKLE_BATCH if mode == "merkle" else 100),
            ).fetchall()
            records, size = [], 0
            for row in rows:
                if (
                    mode == "full"
                    and records
                    and size + len(row[0].encode()) > MAX_BATCH_BYTES
                ):
                    break
                records.append(json.loads(row[0]))
                size += len(row[0].encode())
            if not records:
                return False
            if mode == "merkle":
                ids = [r["event_id"] for r in records]
                identity = merkle.root(ids)
                memos = [
                    merkle.memo(
                        identity, len(ids), records[0]["sequence"], records[-1]["sequence"]
                    )
                ]
            else:
                identity, memos = encode_batch(records)
            db.execute(
                """INSERT INTO batches(batch_id,run_id,first_sequence,last_sequence,mode,root)
                VALUES (?,?,?,?,?,?)""",
                (
                    identity,
                    run_id,
                    records[0]["sequence"],
                    records[-1]["sequence"],
                    mode,
                    identity if mode == "merkle" else None,
                ),
            )
            db.executemany(
                "INSERT INTO event_batches VALUES (?,?)",
                [(r["event_id"], identity) for r in records],
            )
            db.executemany(
                "INSERT INTO parts(batch_id,part_num,memo) VALUES (?,?,?)",
                [(identity, i, memo) for i, memo in enumerate(memos)],
            )
        return True

    def batch_of(self, event_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute(
                """SELECT b.* FROM event_batches eb JOIN batches b ON b.batch_id=eb.batch_id
                WHERE eb.event_id=?""",
                (event_id,),
            ).fetchone()
        return dict(row) if row else None

    def batch_event_ids(self, batch_id: str) -> list[str]:
        """The batch's event ids in sequence order: the Merkle tree's leaves."""
        with self.connect() as db:
            return [
                r[0]
                for r in db.execute(
                    """SELECT e.event_id FROM event_batches eb JOIN events e
                    ON e.event_id=eb.event_id WHERE eb.batch_id=? ORDER BY e.sequence""",
                    (batch_id,),
                )
            ]

    def batches(self, run_id: str) -> list[dict]:
        """Every batch with its transactions, oldest first: the chain of blocks."""
        with self.connect() as db:
            batches = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM batches WHERE run_id=? ORDER BY first_sequence",
                    (run_id,),
                )
            ]
            for batch in batches:
                batch["transactions"] = [
                    dict(r)
                    for r in db.execute(
                        """SELECT DISTINCT t.signature,t.state,t.slot FROM parts p
                        JOIN transactions t ON t.transaction_id=p.transaction_id
                        WHERE p.batch_id=? ORDER BY t.transaction_id""",
                        (batch["batch_id"],),
                    )
                ]
                batch["parts"] = db.execute(
                    "SELECT COUNT(*) FROM parts WHERE batch_id=?", (batch["batch_id"],)
                ).fetchone()[0]
                batch["record_count"] = db.execute(
                    "SELECT COUNT(*) FROM event_batches WHERE batch_id=?",
                    (batch["batch_id"],),
                ).fetchone()[0]
        return batches

    def status(self, run_id: str | None = None) -> dict:
        run = self.run(run_id)
        if not run:
            return {"status": "unaudited", "records": 0, "finalized_records": 0}
        with self.connect() as db:
            counts = db.execute(
                """SELECT COUNT(*),COALESCE(SUM(b.state='finalized'),0)
                FROM events e LEFT JOIN event_batches eb ON e.event_id=eb.event_id
                LEFT JOIN batches b ON b.batch_id=eb.batch_id WHERE e.run_id=?""",
                (run["run_id"],),
            ).fetchone()
            transactions = db.execute(
                "SELECT COUNT(*) FROM transactions WHERE run_id=?", (run["run_id"],)
            ).fetchone()[0]
        return dict(
            run,
            records=counts[0],
            finalized_records=counts[1],
            pending_records=counts[0] - counts[1],
            transactions=transactions,
        )

    def receipts(self, event_id: str) -> list[dict]:
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    """SELECT DISTINCT t.signature,t.state,t.slot
                FROM event_batches eb JOIN parts p ON p.batch_id=eb.batch_id
                JOIN transactions t ON t.transaction_id=p.transaction_id
                WHERE eb.event_id=? ORDER BY t.transaction_id""",
                    (event_id,),
                )
            ]
