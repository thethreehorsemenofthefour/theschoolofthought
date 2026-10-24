# Changes from original MiroFish

Baseline: `thethreehorsemenofthefour/MiroFish` commit
`7657031ac01184afe2cb220f5ee3545573b5e843`.

This file records all additions and modifications made for the Solana decision
audit trail. It is updated with each implementation milestone.

## 1. Durable audit foundation

- Added the independent `backend/mirofish_audit` package: canonical,
  content-addressed records, per-agent parent links, a SQLite WAL outbox,
  immutable event payloads, and lossless, bounded Solana Memo chunk encoding.
- Added tests for concurrency, identity, persistence, encoding, and graph edges.
- Updated `.gitignore` to exclude project-local tools, caches, temporary files,
  secrets, validator data, and lint caches.

## 2. Solana publication and verification

- Added a bounded async RPC publisher, real Ed25519 transaction signing, durable
  signed transaction recovery, finalized-status checks, and expiry reconciliation.
- Added cluster/signer identity checks and on-chain verification by reconstructing
  and validating signed Memo transactions. Pruned history returns unavailable.
- Added the pinned `solders` dependency to both backend manifests and refreshed
  `backend/uv.lock`; included the audit package in the backend wheel.
- Added five publisher tests covering finality, ambiguous sends, restart recovery,
  cluster mismatch, blockhash expiry, signed transaction size, and retrieval.

## 3. Agent capture and simulation barriers

- Added supported CAMEL tool wrappers that request high-level summaries with
  each selected action, validate and strip metadata, then record decisions and
  actual outcomes without extra summarization requests.
- Added interview capture that preserves ordinary answer/trace formatting.
- Connected Twitter, Reddit, and parallel runners to one shared audit runtime.
  Both platforms, including empty rounds, wait for finalized publication.
- Added round manifests with participant lists, counts, and record digests;
  capture errors and cancellation release blocked peers and preserve the outbox.
- Corrected Twitter initial-event handling to preserve multiple configured posts
  from the same agent. Invalid initial-agent references now fail audited runs.
- Added four runtime tests for concurrency, empty rounds, missing summaries,
  interview compatibility, shared publication, and stop responsiveness.

## 4. Merkle anchoring (default)

- Added `mirofish_audit/merkle.py`: a binary Merkle tree over event ids with
  separate leaf/node prefixes (RFC 6962 style) and odd nodes promoted, not duplicated.
- `MIROFISH_AUDIT_ANCHOR=merkle` (default) anchors each batch as one small Memo,
  `GOT1:<root>:<count>:<first_seq>:<last_seq>`, so a whole round needs one
  transaction. `full` keeps the original compressed full-record memos.
- `verify_event` checks Merkle batches by recomputing the root and the event's
  proof, then matching the finalized, run-signed memo on chain. Added
  `verify_record` for pasted (possibly edited) records.
- `SOLANA_MAX_IN_FLIGHT` sets how many transactions are in flight at once.
- Older audit databases get the new `mode` and `root` batch columns on open.

## 5. Exposed reasoning and annotations

- Agents' models can be asked to expose reasoning with `LLM_MODEL_CONFIG`
  (a JSON object of extra request settings, passed to CAMEL as `model_config_dict`).
- `capture.py` reads exposed reasoning (`reasoning_content`, `reasoning`, or
  `<think>`/`<thought>` blocks) from each raw completion via CAMEL's
  `_handle_batch_response`. The raw text is kept in a local `reasoning` table that
  is never published; decision records carry `reasoning_sha256`,
  `reasoning_source` and `reasoning_chars`.
- `annotator.py`: an optional small model (`MIROFISH_ANNOTATOR_ENABLED=true`,
  `ANNOTATOR_MODEL_NAME`, and an OpenAI-compatible endpoint) reads each round's
  decisions, preferring exposed reasoning, and returns main points, a stance from
  -1 to 1 and assumption ids, in one batched call per round. Each result is an
  `annotation` event pointing at its decision, appended before the round
  manifest, so it is anchored in the same round. Failures are recorded as
  `annotation_error` events and do not stop the run.
- The simulation config can carry `audit_question`, `audit_assumptions`
  (`[{id, text}]`), `audit_data_snapshots` and `audit_forecasts`; they are
  recorded right after `run_start`.

## 6. Chain dashboard

- `mirofish_audit/dashboard.py` and `flask_api.py` serve `/api/audit/...`:
  simulations, runs, the chain of blocks, a block's records and Merkle tree, a
  record with its proof and annotation, the thought graph, and `POST verify`.
- Frontend route `/chain/:simulationId?` (`ChainView.vue`, `components/chain/`)
  shows the blocks, the Merkle tree with proof paths, record details, on-chain
  verification, a tamper test and a per-agent thought graph.
- `scripts/seed_audit_demo.py` seeds a demo market-entry run (add `--publish`
  to anchor it on devnet).

## Design boundary

The trail records explicit high-level decision summaries and observed outcomes.
Reasoning text that a provider deliberately exposes is kept locally and only its
hash is recorded; hidden model reasoning is never extracted. All generated files
stay in this checkout.

## Validation

Implementation and network validation results will be recorded below as they
are completed. A pending submission is never described as finalized.

- Foundation: six focused tests pass, including concurrent append chains and
  corrupt/missing multilingual Memo chunks.
- Foundation + publisher: 11 tests pass. These use real signed transaction bytes
  with a simulated RPC; live network validation remains pending.
- Foundation + publisher + runtime: 15 tests pass; runner sources compile.
- Merkle anchoring, reasoning capture, annotations: 38 audit tests pass (simulated
  RPC). Live devnet validation is still pending.
