#!/usr/bin/env python3
"""Measure durable recording and lossless Memo batching without network calls."""

import argparse
import json
import math
import tempfile
import time
from pathlib import Path

from mirofish_audit.records import canonical
from mirofish_audit.store import AuditStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=1000)
    args = parser.parse_args()
    if not 1 <= args.records <= 100_000:
        parser.error("records must be between 1 and 100000")
    directory = Path(__file__).resolve().parents[1] / ".local/tmp"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        store = AuditStore(Path(temporary) / "audit.sqlite3")
        run = store.create_run("benchmark", "offline", "offline")
        timings, raw_bytes = [], 0
        start = time.perf_counter()
        for index in range(args.records):
            before = time.perf_counter()
            event = store.append(
                run,
                "decision",
                platform="twitter",
                agent_id=index % 20,
                round_num=1,
                summary_source="fixture",
                decision_summary="Express support for the proposal",
                selection_reasons=["The proposed cost matches my stated priorities"],
                salient_observations=["The post describes a lower price"],
                action="CREATE_POST",
                action_args={"content": f"Public fixture statement {index}"},
            )
            timings.append((time.perf_counter() - before) * 1000)
            raw_bytes += len(canonical(event))
        recording_ms = (time.perf_counter() - start) * 1000
        start = time.perf_counter()
        while store.prepare_batch(run):
            pass
        with store.connect() as db:
            memo_count, memo_bytes = db.execute(
                "SELECT COUNT(*), SUM(length(memo)) FROM parts"
            ).fetchone()
        print(
            json.dumps(
                {
                    "records": args.records,
                    "recording_ms_total": round(recording_ms, 2),
                    "recording_ms_mean": round(sum(timings) / len(timings), 3),
                    "recording_ms_p95": round(
                        sorted(timings)[int((len(timings) - 1) * 0.95)], 3
                    ),
                    "batch_encoding_ms": round((time.perf_counter() - start) * 1000, 2),
                    "canonical_record_bytes": raw_bytes,
                    "memo_bytes": memo_bytes,
                    "memo_count": memo_count,
                    "estimated_transactions_at_one_checkpoint": math.ceil(
                        memo_count / 2
                    ),
                    "additional_summarization_calls": 0,
                },
                indent=2,
            )
        )
        store.close()


if __name__ == "__main__":
    main()
