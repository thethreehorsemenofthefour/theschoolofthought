"""Bounded-memory read models shared by Flask and the command-line tools."""

import json

from .records import graph_edges
from .runtime import store_path
from .store import AuditStore


def open_store(simulation_dir):
    path = store_path(simulation_dir)
    return AuditStore(path) if path.exists() else None


def read_status(simulation_dir, run_id=None):
    store = open_store(simulation_dir)
    if store is None:
        return {
            "status": "unaudited",
            "records": 0,
            "finalized_records": 0,
            "pending_records": 0,
        }
    status = store.status(run_id)
    if status.get("run_id"):
        with store.connect() as db:
            status["waiting_round"] = db.execute(
                "SELECT MAX(round_num) FROM events WHERE run_id=?", (status["run_id"],)
            ).fetchone()[0]
            if status["status"] != "waiting_for_finality":
                status["waiting_round"] = None
            status["capture_errors"] = db.execute(
                "SELECT COUNT(*) FROM events WHERE run_id=? AND kind IN ('capture_error','outcome_unknown')",
                (status["run_id"],),
            ).fetchone()[0]
            status["runs"] = [
                dict(row)
                for row in db.execute(
                    "SELECT run_id,status,created_at FROM runs ORDER BY rowid DESC LIMIT 20"
                )
            ]
    return status


def graph_stream(store: AuditStore, run_id: str):
    """Export one sequence snapshot; no full graph or source texts in memory."""
    with store.connect() as db:
        through = db.execute(
            "SELECT COALESCE(MAX(sequence),0) FROM events WHERE run_id=?", (run_id,)
        ).fetchone()[0]
    yield (
        json.dumps(
            {"schema_version": 1, "run_id": run_id, "through_sequence": through}
        )[:-1]
        + ',"nodes":['
    )
    first = True
    with store.connect() as db:
        for row in db.execute(
            "SELECT payload FROM graph_nodes WHERE run_id=? AND created_sequence<=? ORDER BY node_id",
            (run_id, through),
        ):
            yield ("" if first else ",") + row[0]
            first = False
    for record in store.iterate(run_id, through=through):
        node = dict(record, id=record["event_id"], type=record["kind"])
        yield ("" if first else ",") + json.dumps(
            node, ensure_ascii=False, separators=(",", ":")
        )
        first = False
    yield '],"edges":['
    first = True
    for record in store.iterate(run_id, through=through):
        for edge in graph_edges(record):
            yield ("" if first else ",") + json.dumps(edge, separators=(",", ":"))
            first = False
    yield '],"publications":['
    first = True
    with store.connect() as db:
        for row in db.execute(
            """SELECT DISTINCT eb.event_id,eb.batch_id,t.signature,t.state,t.slot
            FROM events e JOIN event_batches eb ON eb.event_id=e.event_id
            JOIN parts p ON p.batch_id=eb.batch_id LEFT JOIN transactions t ON t.transaction_id=p.transaction_id
            WHERE e.run_id=? AND e.sequence<=? ORDER BY e.sequence,t.transaction_id""",
            (run_id, through),
        ):
            yield ("" if first else ",") + json.dumps(dict(row), separators=(",", ":"))
            first = False
    yield "]}"
