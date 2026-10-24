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

## Design boundary

## 2. Solana publication and verification

- Added a bounded async RPC publisher, real Ed25519 transaction signing, durable
  signed transaction recovery, finalized-status checks, and expiry reconciliation.
- Added cluster/signer identity checks and on-chain verification by reconstructing
  and validating signed Memo transactions. Pruned history returns unavailable.
- Added the pinned `solders` dependency to both backend manifests and refreshed
  `backend/uv.lock`; included the audit package in the backend wheel.
- Added five publisher tests covering finality, ambiguous sends, restart recovery,
  cluster mismatch, blockhash expiry, signed transaction size, and retrieval.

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
