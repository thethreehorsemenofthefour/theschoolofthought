"""Read models for the audit chain dashboard: blocks, trees, records and the thought graph."""

import json
import os
import re
from collections import Counter
from pathlib import Path
from urllib.parse import quote, urlparse

from . import merkle
from .runtime import store_path
from .store import AuditStore

SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
# MiroFish's names for its two simulated worlds (internal platform keys twitter/reddit)
WORLD_NAMES = {"twitter": "Info Plaza", "reddit": "Topic Community"}
MAX_TREE_LEAVES = 1024
DEFAULT_RPC = "https://api.devnet.solana.com"


def explorer_url(kind: str, value: str, rpc_url: str | None = None) -> str:
    """Solana Explorer link for a tx or address on the configured cluster (no credentials)."""
    url = rpc_url or os.environ.get("SOLANA_RPC_URL", DEFAULT_RPC)
    if "devnet" in url:
        suffix = "?cluster=devnet"
    elif "testnet" in url:
        suffix = "?cluster=testnet"
    elif "mainnet" in url:
        suffix = ""
    else:
        parsed = urlparse(url)
        suffix = "?cluster=custom&customUrl=" + quote(f"{parsed.scheme}://{parsed.netloc}{parsed.path}", safe="")
    return f"https://explorer.solana.com/{kind}/{value}{suffix}"


def _roots(data_dir) -> list[Path]:
    """One directory or several: MiroFish simulations and testing-app runs."""
    if isinstance(data_dir, (list, tuple)):
        return [Path(d) for d in data_dir]
    return [Path(data_dir)]


def _source(root: Path) -> str:
    return "testing app" if ".local" in root.parts else "simulation"


def open_store(data_dir, simulation_id: str) -> AuditStore:
    if not SAFE_ID.match(simulation_id or ""):
        raise LookupError("Unknown simulation")
    for root in _roots(data_dir):
        path = store_path(root / simulation_id)
        if path.exists():
            return AuditStore(path)
    raise LookupError("This simulation has no audit trail yet")


def resolve_run(store: AuditStore, run_id: str | None) -> str:
    run = store.run(run_id) if run_id else store.run()
    if not run:
        raise LookupError("No audit run found")
    return run["run_id"]


def list_simulations(data_dir) -> list[dict]:
    found, seen = [], set()
    for root in _roots(data_dir):
        if not root.exists():
            continue
        for entry in root.iterdir():
            path = store_path(entry)
            if (entry.is_dir() and SAFE_ID.match(entry.name) and path.exists()
                    and entry.name not in seen):
                seen.add(entry.name)
                store = AuditStore(path)
                try:
                    found.append({"simulation_id": entry.name, "source": _source(root),
                                  "runs": len(store.runs()), "latest": store.status(),
                                  "updated": path.stat().st_mtime})
                finally:
                    store.close()
    return sorted(found, key=lambda s: s["updated"], reverse=True)


def _payloads(store: AuditStore, batch_id: str) -> list[dict]:
    with store.connect() as db:
        return [json.loads(r[0]) for r in db.execute("""SELECT e.payload FROM event_batches eb
            JOIN events e ON e.event_id=eb.event_id WHERE eb.batch_id=? ORDER BY e.sequence""", (batch_id,))]


def _label(records: list[dict]) -> str:
    rounds = sorted({(r["platform"], r["round_num"]) for r in records if r["round_num"] >= 0})
    if not rounds:
        return "Setup" if any(r["kind"] in ("run_start", "question", "assumption") for r in records) else "System"
    numbers = sorted({n for _, n in rounds})
    platforms = sorted({p for p, _ in rounds})
    span = f"Round {numbers[0]}" if len(numbers) == 1 else f"Rounds {numbers[0]}–{numbers[-1]}"
    # A round normally closes both simulated worlds in one block; name a world only when alone.
    if len(platforms) == 1:
        return f"{span} · {WORLD_NAMES.get(platforms[0], platforms[0])}"
    return span


def _block_summary(index: int, batch: dict, records: list[dict]) -> dict:
    stances = [r["stance"] for r in records if r["kind"] == "annotation" and isinstance(r.get("stance"), (int, float))]
    return {
        "index": index,
        "batch_id": batch["batch_id"],
        "mode": batch.get("mode") or "full",
        "root": batch.get("root"),
        "state": batch["state"],
        "first_sequence": batch["first_sequence"],
        "last_sequence": batch["last_sequence"],
        "record_count": batch["record_count"],
        "memo_parts": batch["parts"],
        "label": _label(records),
        "kinds": dict(Counter(r["kind"] for r in records)),
        "avg_stance": round(sum(stances) / len(stances), 3) if stances else None,
        "with_reasoning": sum(1 for r in records if r["kind"] == "decision" and r.get("reasoning_sha256")),
        "transactions": [dict(t, url=explorer_url("tx", t["signature"])) for t in batch["transactions"]],
    }


def chain_view(store: AuditStore, run_id: str) -> dict:
    status = store.status(run_id)
    blocks = [_block_summary(i, b, _payloads(store, b["batch_id"])) for i, b in enumerate(store.batches(run_id))]
    batched = sum(b["record_count"] for b in blocks)
    run = store.run(run_id)
    return {
        "run": status,
        "signer_url": explorer_url("address", run["signer"]) if run and run.get("signer") else None,
        "blocks": blocks,
        "unbatched_records": status["records"] - batched,
    }


def chain_full_view(store: AuditStore, run_id: str) -> dict:
    """Every block with its Merkle leaves (one per record, in leaf order), for drawing
    the whole chain with each block's tree in one request."""
    view = chain_view(store, run_id)
    names = {}
    for index, batch in enumerate(store.batches(run_id)):
        records = _payloads(store, batch["batch_id"])
        for record in records:
            if record["kind"] == "run_start":
                names = {a["agent_id"]: a.get("name") for a in record.get("agents", [])}
        view["blocks"][index]["leaves"] = [{
            "id": r["event_id"], "kind": r["kind"], "agent_id": r.get("agent_id"),
            "subject": r.get("subject_agent_id"), "platform": r.get("platform"), "round": r.get("round_num"),
            "action": r.get("action"), "decision_id": r.get("decision_id"),
            "stance": r.get("stance") if r["kind"] == "annotation" else None,
            "summary": (r.get("decision_summary") or "")[:160] if r["kind"] == "decision" else None,
        } for r in records]
    view["agents"] = {str(k): v for k, v in names.items()}
    view["worlds"] = WORLD_NAMES
    return view


def block_view(store: AuditStore, run_id: str, batch_id: str) -> dict:
    batches = store.batches(run_id)
    index = next((i for i, b in enumerate(batches) if b["batch_id"] == batch_id), None)
    if index is None:
        raise LookupError("Unknown block")
    records = _payloads(store, batch_id)
    block = _block_summary(index, batches[index], records)
    ids = [r["event_id"] for r in records]
    tree = merkle.tree_hex(ids) if block["mode"] == "merkle" and len(ids) <= MAX_TREE_LEAVES else None
    return {"block": block, "records": records, "tree": tree,
            "annotations": _annotations_by_decision(store, run_id)}


def _annotations_by_decision(store: AuditStore, run_id: str) -> dict:
    found = {}
    for record in store.events(run_id, kind="annotation", limit=1_000_000):
        found[record["decision_id"]] = record
    return found


def event_view(store: AuditStore, run_id: str, event_id: str) -> dict:
    record = store.event(run_id, event_id)
    if record is None:
        raise LookupError("Unknown record")
    batch = store.batch_of(event_id)
    proof = None
    if batch and batch.get("mode") == "merkle":
        ids = store.batch_event_ids(batch["batch_id"])
        index = ids.index(event_id)
        proof = {"root": batch["root"], "leaf_index": index, "leaf_count": len(ids),
                 "steps": merkle.proof(ids, index)}
    annotation = _annotations_by_decision(store, run_id).get(event_id)
    reasoning = store.reasoning(record["reasoning_sha256"]) if record.get("reasoning_sha256") else None
    return {
        "record": record,
        "batch": {k: batch[k] for k in ("batch_id", "mode", "root", "state")} if batch else None,
        "proof": proof,
        "annotation": annotation,
        "receipts": [dict(r, url=explorer_url("tx", r["signature"])) for r in store.receipts(event_id)],
        "reasoning": {"source": reasoning["source"], "chars": len(reasoning["text"]),
                      "text": reasoning["text"]} if reasoning else None,
    }


def _content(args: dict) -> str | None:
    for key in ("content", "quote_content", "query"):
        if isinstance(args.get(key), str) and args[key].strip():
            return args[key][:600]
    return None


def decisions_view(store: AuditStore, run_id: str) -> dict:
    """Every decision with its outcome, annotation and the block that anchors it.

    This is what the MiroFish screens use to attach chain data to feed items,
    agents and graph nodes without loading block after block.
    """
    names, question, assumptions = {}, None, []
    outcomes, annotations, errors, decisions = {}, {}, [], []
    for record in store.iterate(run_id):
        kind = record["kind"]
        if kind == "run_start":
            names = {a["agent_id"]: a.get("name") for a in record.get("agents", [])}
        elif kind == "question":
            question = record.get("text")
        elif kind == "assumption":
            assumptions.append({"id": record["assumption_id"], "text": record["text"]})
        elif kind in ("outcome", "outcome_unknown") and record.get("decision_id"):
            outcomes[record["decision_id"]] = {"known": kind == "outcome", "success": record.get("success"),
                                               "result": record.get("result") or {}}
        elif kind == "annotation":
            annotations[record["decision_id"]] = {
                "event_id": record["event_id"], "main_points": record.get("main_points", []),
                "stance": record.get("stance"), "assumptions": record.get("assumptions", []),
                "model": record.get("annotator_model"), "basis": record.get("basis")}
        elif kind == "capture_error":
            errors.append({"event_id": record["event_id"], "platform": record.get("platform"),
                           "round": record.get("round_num"), "agent_id": record.get("agent_id"),
                           "reason": record.get("reason")})
        elif kind == "decision":
            decisions.append(record)

    blocks = {}
    for index, batch in enumerate(store.batches(run_id)):
        tx = batch["transactions"][0] if batch["transactions"] else None
        info = {"index": index, "batch_id": batch["batch_id"], "state": batch["state"], "root": batch.get("root"),
                "signature": tx["signature"] if tx else None, "slot": tx.get("slot") if tx else None,
                "url": explorer_url("tx", tx["signature"]) if tx else None}
        for event_id in store.batch_event_ids(batch["batch_id"]):
            blocks[event_id] = info

    def view(record):
        args = record.get("action_args") or {}
        return {
            "event_id": record["event_id"], "platform": record.get("platform"), "round": record.get("round_num"),
            "agent_id": record.get("agent_id"), "agent": names.get(record.get("agent_id")),
            "entity_uuid": record.get("entity_uuid"), "action": record.get("action"),
            "action_args": {k: v for k, v in args.items() if isinstance(v, (str, int, float, bool)) or v is None},
            "content": _content(args), "summary_source": record.get("summary_source"),
            "decision_summary": record.get("decision_summary"),
            "selection_reasons": record.get("selection_reasons", []),
            "salient_observations": record.get("salient_observations", []),
            "has_reasoning": bool(record.get("reasoning_sha256")), "timestamp": record.get("timestamp"),
            "previous_id": record.get("previous_id"),
            "outcome": outcomes.get(record["event_id"]), "annotation": annotations.get(record["event_id"]),
            "block": blocks.get(record["event_id"]),
        }

    return {"run": store.status(run_id), "question": question, "assumptions": assumptions,
            "agents": {str(k): v for k, v in names.items()}, "decisions": [view(r) for r in decisions],
            "capture_errors": errors}


def graph_view(store: AuditStore, run_id: str) -> dict:
    """Decisions as nodes; edges for an agent's previous decision and for reactions."""
    records = list(store.iterate(run_id))
    annotations = {r["decision_id"]: r for r in records if r["kind"] == "annotation"}
    names = {}
    for record in records:
        if record["kind"] == "run_start":
            names = {a["agent_id"]: a.get("name") for a in record.get("agents", [])}
    created = {}  # (platform, kind, id) -> decision that created it
    for record in records:
        result = record.get("result") or {}
        if record["kind"] == "outcome" and record.get("decision_id"):
            for key, kind in (("post_id", "post"), ("new_post_id", "post"), ("comment_id", "comment")):
                if result.get(key) is not None:
                    created.setdefault((record["platform"], kind, str(result[key])), record["decision_id"])
    nodes, edges, last = [], [], {}
    for record in records:
        if record["kind"] != "decision":
            continue
        tag = annotations.get(record["event_id"], {})
        nodes.append({
            "id": record["event_id"], "agent_id": record.get("agent_id"),
            "agent": names.get(record.get("agent_id")) or f"agent {record.get('agent_id')}",
            "platform": record["platform"], "round": record["round_num"], "action": record.get("action"),
            "summary": record.get("decision_summary"), "stance": tag.get("stance"),
            "assumptions": tag.get("assumptions", []), "main_points": tag.get("main_points", []),
        })
        key = (record["platform"], record.get("agent_id"))
        if key in last:
            edges.append({"source": last[key], "target": record["event_id"], "type": "previous"})
        last[key] = record["event_id"]
        for ref in record.get("source_references", []):
            origin = created.get((ref["platform"], ref["kind"], str(ref["id"])))
            if origin and origin != record["event_id"]:
                edges.append({"source": origin, "target": record["event_id"], "type": ref["relation"]})
    return {"nodes": nodes, "edges": edges}
