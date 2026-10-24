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

## Design boundary

The trail records explicit high-level decision summaries and observed outcomes.
It does not extract private model reasoning. Sentiment classification and a new
frontend are outside this change. All generated files stay in this checkout.

## Validation

Implementation and network validation results will be recorded below as they
are completed. A pending submission is never described as finalized.

- Foundation: six focused tests pass, including concurrent append chains and
  corrupt/missing multilingual Memo chunks.
- Foundation + publisher: 11 tests pass. These use real signed transaction bytes
  with a simulated RPC; live network validation remains pending.
- Foundation + publisher + runtime: 15 tests pass; runner sources compile.
- Locked backend dependency environment: all 148 backend tests pass.
- Live self-hosted Solana: seven records finalized in three transactions and
  independently recovered and verified, with zero pending records.
- Devnet RPC was reachable, but its faucet returned HTTP 429. Following the
  user's updated instruction, verification now uses the local validator only.

- Native self-hosted integration: all three runners pass (Twitter, Reddit, and
  parallel), with equal audited/baseline model-call counts and finalized records.
