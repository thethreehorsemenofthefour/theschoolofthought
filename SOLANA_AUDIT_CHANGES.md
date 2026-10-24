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
