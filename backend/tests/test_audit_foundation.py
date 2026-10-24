import copy
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from mirofish_audit.codec import MEMO_BYTES, decode_batch, encode_batch
from mirofish_audit.records import CaptureError, digest, graph_edges, summary_fields
from mirofish_audit.store import AuditStore


@pytest.fixture
def audit(tmp_path):
    store = AuditStore(tmp_path / "audit.sqlite3")
    return store, store.create_run("sim-1", "genesis", "signer")


def test_summary_validation_and_argument_separation():
    args = {
        "content": "A post",
        "decision_summary": "Express support",
        "selection_reasons": ["The proposal meets my stated priorities"],
        "salient_observations": ["The author proposed a lower price"],
    }
    clean, summary = summary_fields(args)
    assert clean == {"content": "A post"}
    assert len(args) == 4
    assert summary["selection_reasons"]
    for invalid in (
        {},
        {**args, "selection_reasons": []},
        {**args, "decision_summary": " "},
        {**args, "salient_observations": [42]},
    ):
        with pytest.raises(CaptureError):
            summary_fields(invalid)


def test_concurrent_records_have_unbroken_parents_and_immutable_payloads(audit):
    store, run = audit
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(
            pool.map(
                lambda n: store.append(
                    run,
                    "decision",
                    platform="twitter",
                    agent_id=1,
                    round_num=1,
                    decision_summary=str(n),
                ),
                range(40),
            )
        )
    records = list(store.iterate(run))
    assert len(records) == 40
    for index, record in enumerate(records):
        data = copy.deepcopy(record)
        event_id = data.pop("event_id")
        assert event_id == digest(data)
        assert record["previous_id"] == (
            records[index - 1]["event_id"] if index else None
        )
    with (
        pytest.raises(sqlite3.IntegrityError, match="immutable"),
        store.connect() as db,
    ):
        db.execute("UPDATE events SET payload='{}'")
    assert AuditStore(store.path).status(run)["pending_records"] == 40


def test_platforms_runs_and_agents_have_separate_parent_streams(audit):
    store, run = audit
    a = store.append(run, "decision", platform="twitter", agent_id=1)
    b = store.append(run, "decision", platform="reddit", agent_id=1)
    c = store.append(run, "decision", platform="twitter", agent_id=2)
    assert a["previous_id"] is b["previous_id"] is c["previous_id"] is None
    other = store.create_run("sim-1", "genesis", "signer")
    assert (
        store.append(other, "decision", platform="twitter", agent_id=1)["previous_id"]
        is None
    )


def test_lossless_multilingual_chunks_and_tamper_detection(audit):
    store, run = audit
    records = [
        store.append(run, "decision", decision_summary="支持 🌍 مرحبا café " * 1000)
    ]
    _, memos = encode_batch(records)
    assert all(len(m.encode()) <= MEMO_BYTES for m in memos)
    assert decode_batch(list(reversed(memos))) == records
    with pytest.raises(ValueError):
        decode_batch(memos[:-1])
    with pytest.raises(ValueError):
        decode_batch([memos[0][:-5] + "AAAAA", *memos[1:]])


def test_batch_assignment_is_durable_and_idempotent(audit):
    store, run = audit
    record = store.append(run, "decision", agent_id=1)
    assert store.prepare_batch(run)
    assert not store.prepare_batch(run)
    with store.connect() as db:
        parts = [r[0] for r in db.execute("SELECT memo FROM parts ORDER BY part_num")]
    assert decode_batch(parts) == [record]
    assert store.receipts(record["event_id"]) == []


def test_graph_edges_distinguish_order_outcome_and_interaction(audit):
    store, run = audit
    decision = store.append(
        run,
        "decision",
        platform="twitter",
        agent_id=2,
        source_references=[
            {"platform": "twitter", "kind": "post", "id": "7", "relation": "like_post"}
        ],
    )
    outcome = store.append(
        run, "outcome", platform="twitter", agent_id=2, decision_id=decision["event_id"]
    )
    assert {e["type"] for e in graph_edges(decision)} == {"authored", "like_post"}
    assert {e["type"] for e in graph_edges(outcome)} == {
        "authored",
        "precedes",
        "outcome",
    }
