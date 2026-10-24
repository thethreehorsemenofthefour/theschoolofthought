# Self-hosted Solana decision audit

This fork records agents' explicit high-level explanations, stated reasons,
salient observations, selected actions, and outcomes. Summaries are requested
alongside the ordinary tool call; there is no separate summarization request.
Private provider reasoning fields and internal reasoning transcripts are not
collected. See [the complete change inventory](SOLANA_AUDIT_CHANGES.md).

The design follows the immutable nodes, content identities, parent links, and
outcome provenance discussed in [GitOfThoughts](https://arxiv.org/html/2606.14470v1).

## Local setup

Run commands from the repository root. The environment script sets project-local
paths for virtual environments, Python downloads, caches, and temporary files.
Audit databases remain under their simulation directories; existing application
logs retain their paths inside this checkout.

```bash
source scripts/project_env.sh
# Dependencies and the pinned validator are already installed in this checkout.
# For a fresh checkout, provision dependencies and the validator before going offline:
# uv sync --project backend --extra dev --locked --python 3.12
# python scripts/install_local_solana.py

# Terminal 1: resumes the existing project-local ledger; never resets by default.
bash scripts/start_local_solana.sh

# Terminal 2:
source scripts/project_env.sh
# Create a signer only if one is absent; never overwrite an existing key.
if [[ ! -f .local/solana/payer.json ]]; then
  .local/backend-venv/bin/python -m mirofish_audit.cli keygen
fi
.local/backend-venv/bin/python -m mirofish_audit.cli airdrop
.local/backend-venv/bin/python -m mirofish_audit.cli check
.local/backend-venv/bin/python -m mirofish_audit.cli smoke .local/smoke-local
```

The default RPC is `http://127.0.0.1:8899`. The local validator provides its own
test-SOL faucet; auditing and verification require no hosted Solana service.
The signer created for this checkout already exists in
`.local/solana/payer.json`; it is ignored by Git and readable only by its owner.
The smoke command uses clearly labelled synthetic records, waits for finality,
then independently verifies their signed transactions and recovered text.

The installer pins Agave v4.3.2 and checks the official release archive's SHA-256.
It supports Linux x86_64. An existing validator on another platform can be used
through `SOLANA_TEST_VALIDATOR_BIN`. The installer downloads only when its
archive is absent; it is not called automatically by the application.

## Configuration and guarantees

| Variable | Default / purpose |
| --- | --- |
| `MIROFISH_AUDIT_ENABLED` | `true`; new simulation starts validate the audit setup |
| `SOLANA_RPC_URL` | `http://127.0.0.1:8899`; accepts a self-hosted RPC endpoint |
| `SOLANA_KEYPAIR_PATH` | `.local/solana/payer.json`, relative to this repository |
| `SOLANA_COMMITMENT` | `finalized`; weaker settings are rejected |
| `SOLANA_EXPECTED_GENESIS_HASH` | Optional cluster pin, checked at startup |

Both platforms finish a round before its publication checkpoint. Agents remain
concurrent within the round. No platform begins the next round until all its
predecessor round's records have finalized. Empty rounds also participate.
Initial events, explicit abstentions, tool failures, and interviews are covered.
Interview callers receive the ordinary answer after publication completes.

Missing summaries prevent the affected action from executing and fail capture.
Each complete canonical event is limited to 1 MiB; accepted text is never
truncated. Oversized decisions fail before action execution. An overflow while
recording an outcome fails capture and leaves the durable decision for recovery.
Capture-persistence failures remain errors even when the agent framework catches
the underlying exception, so they cannot silently release the round barrier.
RPC outages or fee shortages during publication keep the round waiting, with a
durable outbox and bounded retry backoff. Stop requests preserve pending work.
The backend will not mark a normally exited audited process complete unless its
final run manifest has finalized. `audit/status` explains waiting or failed work.

Each simulation keeps `audit/audit.sqlite3`. Events are append-only, content
addressed with SHA-256, and linked to the preceding event for the same agent and
platform. Round manifests identify participants, counts, and ordered event
digests. The final manifest seals the run's count and platform checkpoints.
Manifest counts cover the preceding records in their scope, excluding the
manifest itself. Event sequence numbers are monotonic within a simulation's
database; event IDs and run IDs provide stable export identities.
The application's signer attests records attributed to simulated agents;
individual agents do not have independent wallets.

Explicit `MIROFISH_AUDIT_ENABLED=false` is a legacy/offline opt-out. Such runs
are unaudited and must not be presented as blockchain-backed. Existing saved
simulations remain readable. The existing LLM and Zep integrations are unchanged;
the integration tests use deterministic local model fixtures without calling
external model, embedding, graph, or Solana services.

## On-chain format and efficiency

SPL Memo instruction data contains complete canonical JSON records, compressed
losslessly with zlib and encoded as base64. No external content URI is needed.
The envelope is `MFA1:<sha256>:<part-index-hex>:<part-count-hex>:<payload>`.
Memos are at most 400 ASCII bytes. Two memos fit in a signed legacy transaction;
serialized transactions are checked against the 1,232-byte legacy limit.
Normal Solana preflight remains enabled, including compute checks.

The outbox groups up to 100 events or approximately 64 KiB of event content per
batch and permits four outstanding transactions. A single accepted event may
exceed that soft batch target while remaining within the decoder's supported
size. Status polling is batched.
Signed bytes and signatures are persisted before submission. An ambiguous send
rebroadcasts the same bytes. Expired transactions are replaced only after expiry
and another historical status check; recovered events retain their original IDs.
Replacement also requires the RPC's retained history to reach the transaction's
original signing slot. If that history is unavailable, publication stays pending
instead of assuming the earlier transaction never landed.
The stored cluster identity is checked again after RPC outages and before signing
new transactions, including when a self-hosted validator restarts.

Keep RPC transaction history enabled on a self-hosted cluster. Preserve the
ledger and complete audit directory together, including live SQLite WAL state.
Use SQLite's backup API or stop the producer before making a database backup.
A validator reset changes cluster
identity and is not a recovery path. If history has been pruned, verification
returns `unavailable`, not `verified`. Local records and receipts remain intact.

## Read APIs and sentiment preparation

All routes use the existing `/api/simulation/<simulation_id>/audit` prefix.
`run_id` selects an older run; omission selects the latest. Status includes a
short run inventory.

| Method and route | Result |
| --- | --- |
| `GET /status` | Cluster, signer, counts, waiting checkpoint, capture errors, and publication status |
| `GET /events` | Cursor pagination; `agent_id`, `platform`, `round`, `limit` filters; transaction receipts |
| `GET /graph` | Streamed JSON snapshot with `nodes`, typed `edges`, and `publications` |
| `GET /events/<event_id>/verify` | Independent signed-transaction and content verification |

Verification returns `verified`, `pending`, `mismatch`, or `unavailable`.
Malformed queries return 400 and missing simulations/runs/events return 404.
The existing run-status response also includes audit status.

Graph event nodes preserve source language, agent IDs, entity UUIDs, platform,
round, timestamps, summary provenance, action arguments, outcomes, and content
hashes. Agent and referenced post/comment nodes make interaction edges resolvable.
`precedes` describes chronology; interaction edges describe actual targets, not
inferred psychological influence. Selected-action edges retain their targets
when an attempt fails; inspect the linked outcome before treating an interaction
as completed. Later sentiment results should reference
`event_id` and entity UUID, with their own model/version metadata, rather than
editing anchored records. No sentiment labels are invented by this change.

## Recovery and tests

Stop the simulation producer before recovering; OS-owned leases prevent a live
producer and recovery process from publishing concurrently.

```bash
source scripts/project_env.sh
.local/backend-venv/bin/python -m mirofish_audit.cli recover \
  backend/uploads/simulations/SIMULATION_ID --run-id RUN_UUID
.local/backend-venv/bin/python -m mirofish_audit.cli export \
  backend/uploads/simulations/SIMULATION_ID --run-id RUN_UUID \
  > .local/decision-graph.json

.local/backend-venv/bin/python -m pytest backend/tests tests -q \
  -o cache_dir=.local/cache/pytest --basetemp=.local/tmp/pytest
RUN_LOCAL_SOLANA_TESTS=1 .local/backend-venv/bin/python -m pytest \
  backend/tests/test_audit_native_integration.py -q \
  -o cache_dir=.local/cache/pytest-native --basetemp=.local/tmp/pytest-native
.local/backend-venv/bin/python scripts/benchmark_audit.py --records 1000
```

Recovery republishes pending records and explicitly records unknown outcomes for
decisions whose producer exited before saving a result. It never re-executes the
action or pretends to restore agent runtime memory. A recovered interrupted run
is labelled `recovered`, not successfully completed. A new run can then begin.

Native integration tests execute the actual Twitter, Reddit, and parallel
runners with OASIS/CAMEL and a local validator. They compare audited and baseline
model-call counts and check that multiple initial posts are preserved.
The native interview case checks that the plain answer survives and its summary
is published using exactly one model call. The benchmark measures local durable
append and encoding costs without network calls; its transaction estimate
describes one checkpoint and excludes additional checkpoint manifests.

One local 1,000-event benchmark measured a 1.268 ms mean durable append,
1.574 ms p95 append, and 75.33 ms batch encoding. The same fixture required
307 memos, estimated at 154 transactions for one checkpoint. Reusing a WAL
connection reduced mean append time from 3.349 ms while retaining
`synchronous=FULL`. These figures depend on the machine, filesystem, and payload;
the fixture is not a production throughput guarantee.
