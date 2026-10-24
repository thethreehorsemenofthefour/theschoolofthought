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

## 4. APIs, graph export, lifecycle checks, and local operations

- Added and registered the `app/api/audit.py` blueprint: status, paginated and
  filtered event reads, streamed graph snapshots, and independent verification.
- Added typed graph-object nodes and edges with existing entity UUIDs, plus
  publication receipts. No sentiment scoring or frontend changes were added.
- Extended the existing simulation run-status response with audit information.
- Added startup preflight validation and a monitor completion check to
  `simulation_runner.py`; incomplete publication cannot become terminal success.
- Added portable producer/publisher leases, a recovery CLI, owner-only local
  key generation, airdrop/check/smoke/export commands, and explicit unknown outcomes.
- Updated `.env.example` and the audit defaults to use self-hosted localhost
  Solana, following the user's updated network requirement. External service
  calls and GitHub pushes are paused while that restriction applies.
- Added project-local environment, checksum-pinned validator installer, and
  persistent-ledger startup scripts. No global tools or configuration are installed.
- Added `SOLANA_AUDIT.md` with setup, record format, APIs, graph semantics,
  recovery, and tests; linked both audit documents from the README.
- Added audit API tests and a test-only configuration default that prevents
  legacy unit tests from submitting transactions. Added opt-in native runner
  integration tests with a deterministic local CAMEL model.
- Formatted only the new audit package and its tests during this milestone.

## 5. Recovery and verification hardening

- Persist the signing slot with each transaction and refuse expired-transaction
  replacement when the RPC has pruned the history needed to resolve its outcome.
  Existing outboxes gain this column without modifying anchored event payloads.
- Keep transient cluster-identity RPC failures inside the publication retry loop.
- Record uncertain tool execution as `outcome_unknown`, and retain explicit
  `success: false` responses as known failures.
- Added a universal 1 MiB canonical-event limit. Oversized decisions fail before
  action execution; outcome-persistence failures remain explicit capture errors.
  Accepted content is never truncated.
- Made capture-persistence errors sticky so framework exception handling cannot
  conceal missing records or release a round with incomplete capture.
- The local airdrop command now waits for finalized faucet funding before return.
- Added six recovery tests covering interrupted decisions, private local keys,
  exclusive leases, RPC restarts, pruned history, and tampered transaction data.
- Added a native interview integration case and an offline durable-recording
  benchmark in `scripts/benchmark_audit.py`.
- Retain a WAL connection across appends to avoid a full checkpoint after every
  event while preserving `synchronous=FULL` durability.
- Added run/sequence and transaction-state indexes for paginated reads, graph
  snapshots, and bounded publisher reconciliation as histories grow.
- Reconcile batch finality even when its transactions were finalized before a
  publisher crash, allowing recovery to settle the batch without resubmission.
- Revalidate cluster identity after outages and before new signing. Enrich
  referenced-agent graph stubs when their entity identity becomes available.
- Added seven edge-case regressions and moved the shared signed-RPC test fixture
  into `backend/tests/audit_fixtures.py`.

## File inventory relative to the baseline

| Changed original files | Change |
| --- | --- |
| `.env.example`, `.gitignore` | Local Solana settings and exclusions for generated artifacts |
| `README.md` | Links to audit setup and this inventory |
| `backend/app/__init__.py`, `backend/app/api/simulation.py` | Register audit APIs and expose audit run status |
| `backend/app/services/simulation_runner.py` | Audit startup validation and final completion checks |
| `backend/pyproject.toml`, `backend/requirements.txt`, `backend/uv.lock` | Pin signing dependency and package the audit module |
| `backend/scripts/run_twitter_simulation.py`, `backend/scripts/run_reddit_simulation.py`, `backend/scripts/run_parallel_simulation.py` | Capture integration, shared round barriers, initial-event handling |

| Added files | Purpose |
| --- | --- |
| `backend/mirofish_audit/*.py` | Canonical records, durable store, capture, leases, runtime barriers, codec, RPC publication, reads, and CLI |
| `backend/app/api/audit.py` | Read and verification routes |
| `backend/tests/conftest.py`, `backend/tests/audit_fixtures.py`, `backend/tests/test_audit_*.py` | Shared fixtures, unit regressions, and opt-in native integration checks |
| `scripts/project_env.sh`, `scripts/install_local_solana.py`, `scripts/start_local_solana.sh` | Project-local tools, persistent validator, and cache setup |
| `scripts/benchmark_audit.py` | Offline recording and batching measurements |
| `SOLANA_AUDIT.md`, `SOLANA_AUDIT_CHANGES.md` | Usage documentation and complete change inventory |

## Design boundary

The trail records explicit high-level decision summaries and observed outcomes.
It does not extract private model reasoning. Sentiment classification and a new
frontend are outside this change. All generated files stay in this checkout.

## Validation

These are observed results; pending work is not described as successful.

- Locked backend dependency environment: the final standard suite passed
  **189 tests** across `backend/tests` and `tests`; the four opt-in native cases
  were skipped in that run and are checked separately against local Solana.
- Publisher and recovery checks: 11 focused tests passed using real signed
  transaction bytes with a simulated RPC.
- Live self-hosted Solana: seven records finalized in three transactions and
  independently recovered and verified, with zero pending records.
- Native self-hosted integration: all three runners pass (Twitter, Reddit, and
  parallel), with equal audited/baseline model-call counts and finalized records.
- Native interview integration: passed with the ordinary answer preserved and
  exactly one model call.
- Final native rerun: all four cases passed together against the self-hosted
  validator after the recovery and persistence fixes (170.61 seconds).
- Local 1,000-event benchmark: mean durable append 1.268 ms, p95 1.574 ms,
  encoding 75.33 ms, 307 memos / 154 estimated transactions at one checkpoint.
  The previous per-event connection lifecycle averaged 3.349 ms on the same
  fixture. These measurements are machine- and payload-dependent.
- Devnet RPC was reachable, but its faucet returned HTTP 429. Following the
  user's updated instruction, subsequent verification uses the local validator
  only. The first three implementation commits were pushed; later commits remain
  local while external service calls are paused.
