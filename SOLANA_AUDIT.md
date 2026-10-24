# Swarm Audit Test Suite

This is a local testing app for giving a swarm arbitrary input, running its
members through a sequence of steps, and inspecting what each member produced. It records explicit decision summaries, the member's stated
reasons and observations, the selected action, and its observed outcome. You can
step through each member's decisions, inspect their relationships in a graph,
and verify the records against self-hosted Solana.

The suite uses local SQLite storage and a local Solana validator. It does not
require Zep Cloud, a hosted database, a paid RPC, or any other hosted service.
AI model calls are optional and occur only when you start a model run. The
built-in demo uses clearly labelled synthetic decisions and needs no AI key.

See [the separate inventory of changes from upstream](SOLANA_AUDIT_CHANGES.md).

## Launch and first use

Run this from the repository root:

```bash
bash scripts/start_test_app.sh
```

Open **http://127.0.0.1:5080**. Keep the launch process running while using the app.
The launcher reuses the local validator or starts it when needed, resumes its
existing ledger, creates a missing local signer, and uses the local test-SOL
faucet when the wallet needs funding. It never resets the ledger or downloads
software automatically. The app and Solana data stay within this repository. Existing local dependencies
and the pinned validator are already available in this checkout. Opening the
app, inspecting results, and running its demo do not download packages or contact
a hosted service.

1. Open **Settings** and check the local Solana connection.
2. Start a **Demo** run to try the suite without an AI key.
3. Select a run, then select one of its swarm members.
4. Use the decision controls to move through that member's recorded history.
5. Use **Verify** to check a record's finalized Solana transaction and content.
6. Open the graph or export it to inspect the complete recorded relationships.

The test harness is task-agnostic: it does not require social-media actions, a
particular industry, or a fixed output structure. The suite also lists existing
audited MiroFish simulations from
`backend/uploads/simulations`. New test scenarios are stored in
`.local/test-app/runs`. The main MiroFish application remains available separately;
this test suite does not require its seed-upload or Zep graph-building workflow.

## AI provider and API key setup

| Run type | Required configuration |
| --- | --- |
| Demo | No model, API key, or external AI service |
| Local model | OpenAI-compatible local server URL and its model name; a real key is usually unnecessary |
| Gemini | Your Gemini API key and model ID |
| Another provider | Its OpenAI-compatible API base URL, API key, and model ID |

Choose the provider in the app's settings. Gemini uses Google's
OpenAI-compatible endpoint:

```text
https://generativelanguage.googleapis.com/v1beta/openai/
```

Use your Gemini key for Gemini; a separate OpenAI API key is not needed.

A typical local model endpoint is:

```text
http://127.0.0.1:11434/v1
```

Enter the model ID supplied by your provider or local server. Selecting Gemini
does not imply that a particular model is free or that your account has access
to it. Provider pricing, quotas, and available models are controlled by that
provider.

External model requests are disabled by default. Enable the explicit remote-model
option before starting a run against Gemini or another remote endpoint. Merely
opening the app, entering a key, viewing results, or running the demo does not
call a remote model. The app requires no Zep key.

Keys are saved in the project-local `.local/test-app/settings.json`, with
owner-only file permissions. The browser receives only whether a key is set;
the saved key is not returned by the read API, written into run artifacts, or
included in exports. Leave the key field blank to retain a saved key for the
same provider and endpoint. When changing provider or endpoint, enter the new
provider's key. These local settings are ignored by Git.

## Create and monitor a run

A test run accepts:

| Input | Meaning |
| --- | --- |
| Mode | Synthetic demo or calls to the configured model |
| Original context | Any text or JSON: the task, question, records, document content, or other data supplied to the swarm |
| Steps | A positive number of decision steps |
| Members | A nonempty list of named members; instructions can be supplied for each |
| Member context | Optional text or JSON provided specifically to that member |

The harness has no fixed member-count or step-count maximum. The selected
model, local machine, request/event sizes, and available resources determine what
can be processed. HTTP requests have an 8 MiB technical body limit, and each
canonical audit event has a 1 MiB limit. The suite does not impose a domain
action list. Text fields are parsed as JSON when valid; other input is retained
as text.

At each step, each member receives the original context, its own instructions
and context, and the preceding outputs made available by the harness. The task
data passed to the member is recorded with its decision so you can distinguish
the original input from what later members were actually shown.
`input_context` contains `context`, `member_context`, and `prior_outputs`. Each
prior-output item records its originating decision event ID, member ID/name,
step, and complete output. All earlier-step outputs are included without
truncation.

A member returns arbitrary JSON output, a concise decision summary, its main
stated reasons, and salient observations. An action label is descriptive metadata;
`RESPOND` is the default when no other label is supplied. A label does not
execute a shell command or an external domain-specific operation; the generic
harness captures the member's returned data. Model mode requires a
provider that supports OpenAI-compatible chat completions with JSON-object
responses. The harness does not impose a fixed output-token budget; the
provider/model still applies its own context and output limits. The output itself can be any JSON value; it is carried inside the
structured decision response rather than forced into a domain schema.

The action/output and brief explanation are requested together, using one model
request per member per step and bounded concurrency. There is no separate
request to reconstruct or summarize a decision afterward. The form shows the
maximum planned model-call count as members × steps; demo runs make zero model
calls.

The run list displays progress and publication status. Within a step, members
can run concurrently. The next step starts only after that step's complete
audit records have finalized on Solana. Waiting for finality is expected and is
shown as a publication state rather than a completed result.

You can stop an active job. A stopped or failed run keeps its recorded data and
any pending publication work. Stopping does not delete history or replay an
uncertain action. A failure is surfaced with its status; it is not presented as
a successful audited run.

## Inspect a swarm member and step through decisions

The member inspector provides the member's name, available instructions and their source,
member-specific context, agent ID, source entity UUID, and counts of recorded
decisions, outcomes, known failures, and unknown outcomes. Selecting a member
limits the timeline to that member's recorded stream and identity.

Use first/previous/next/last controls to step through the timeline. Arrow keys
also navigate when focus is outside an input. The displayed history is ordered
by its recorded sequence, and the selected decision remains selected as live
updates arrive. Imported runs retain their original schema; missing context,
output, or persona fields are shown as unrecorded rather than invented.

Each decision can expose:

| Information | What it means |
| --- | --- |
| Decision summary | A concise explicit explanation supplied with the selected action |
| Selection reasons | The member's main stated reasons for that choice |
| Salient observations | Relevant facts, uncertainty, or other considerations explicitly reported |
| Original/member input | `input_context` separates the shared original context, this member's context, and prior outputs actually provided |
| Output | The member's arbitrary JSON or text output |
| Action and arguments | A free descriptive label and any associated arguments; no fixed action allowlist |
| Outcome | The observed result and explicit success/failure when known |
| Unknown outcome | Execution may have been interrupted; success is not asserted |
| Step, timestamp, sequence | Position in the run and recorded UTC time; legacy exports call the step `round_num` |
| Agent ID and entity UUID | Stable joins between the decision and its member/graph identity |
| Summary provenance | Whether a record came from a model, system-supplied event, or labelled fixture |
| Event ID | SHA-256 identity of the complete canonical record |
| Previous event ID | The preceding record for the same member and platform |
| Decision/outcome links | Which observed outcome belongs to the selected decision |
| Context parent IDs | `context_parent_ids` lists originating decision event IDs for the prior outputs supplied as input |
| Source references | Any explicit references recorded with the decision; imported MiroFish runs can include social interaction targets |
| Publication receipts | Solana transaction signatures, receipt states, and slots when available |
| Raw JSON | The complete underlying record and its available linked information |

A member's stated reasons are self-reported explanations. The suite does not
extract provider-internal reasoning fields or private chain-of-thought. The
recorded input shows what was provided to the member; the output and linked
outcome show what was actually captured.

## Graph, exports, and later sentiment analysis

The on-screen graph groups decisions by member and step.
The plot supports selection of a decision in the member inspector. Its visible
view may be bounded for readability; the export remains the complete graph
snapshot, including all recorded inputs, outputs, context links, outcomes, and
member/decision nodes. Imported MiroFish runs can also contain referenced social
objects.

A graph export contains:

- `schema_version`, run identity, and the exported sequence boundary;
- `nodes` with member identities, decision/outcome content, capture errors,
  manifests, source language, and provenance;
- typed `edges` for authorship, chronological order, decision outcomes, and
  explicit context/dataflow links; imported runs can additionally contain
  interaction targets;
- `publications` that associate event/batch identities with transaction receipts.

Chronological `precedes` edges show order. `context_input` edges connect a prior
decision event ID to the current decision and identify outputs supplied as input; they do not prove psychological influence or
that the model relied on every supplied value. Imported interaction edges show
selected targets and must be read together with their outcomes. Original text is
retained, and the suite does not invent sentiment labels. Future sentiment
results can join to `event_id`, agent ID, and entity UUID, with their own
model/version metadata, without editing the blockchain-backed records.

## Solana verification and persistence

Solana defaults to `http://127.0.0.1:8899`. The signing keypair is
`.local/solana/payer.json`; this local test wallet is already set up in this
checkout and is ignored by Git. It is separate from an AI provider API key.
The local validator has its own test-SOL faucet, so no paid Solana service is
required.

Verification independently reads signed transaction data from the configured
cluster, checks the signer and transaction result, reconstructs all Memo chunks,
and compares the recovered content against the record's SHA-256 identity.

| Verification result | Meaning |
| --- | --- |
| `verified` | Matching record recovered from successful finalized transactions |
| `pending` | Complete finalized publication is not yet available |
| `mismatch` | Retrieved identity, signature, or content does not match |
| `unavailable` | Required RPC transaction history cannot currently be retrieved |

Complete accepted records are stored in SPL Memo transaction data using lossless
zlib/base64 encoding. They are not represented only by off-chain links or hashes.
The local SQLite outbox keeps immutable records, graph projections, transaction
receipts, and signed bytes saved before submission. Each accepted canonical event
is limited to 1 MiB; accepted content is never truncated. Missing explanations,
oversized decisions, or persistence failures prevent a step from silently
advancing with incomplete capture.

The publisher uses bounded batches and four outstanding transactions. An
ambiguous submission rebroadcasts its saved bytes. Expired transactions are
replaced only after expiry, historical status checks, sufficient retained
history, and cluster identity checks. A local validator reset changes cluster
identity and is not a recovery method.

Preserve the complete audit directory and validator ledger together. The SQLite
WAL remains open while recording; use SQLite's backup API or stop the producer
before backing up the database. If historical transactions have been pruned,
local records remain readable but independent verification reports `unavailable`.

## Program interfaces and files

The testing app provides same-origin JSON APIs for settings, run/job discovery,
run creation and stopping, member details, decisions/events, graph export, and
record verification. Errors are returned as JSON rather than silently ignored.

| Testing-app route | Function |
| --- | --- |
| `GET /api/settings` | Read non-secret settings and key-presence flags |
| `POST /api/settings` | Save provider/model and local Solana configuration |
| `POST /api/solana/check` | Check the configured local validator and signer |
| `GET /api/runs` | List discovered runs and current jobs |
| `POST /api/runs` | Start a demo or model test job |
| `GET /api/jobs/<id>` | Read job progress |
| `POST /api/jobs/<id>/stop` | Request a job stop |
| `GET /api/runs/<run_id>` | Read run status and swarm-member details |
| `GET /api/runs/<run_id>/decisions` | Read a member's chronological decision records and linked outcomes |
| `GET /api/runs/<run_id>/events` | Read raw audit events |
| `GET /api/runs/<run_id>/graph` | Read or download a complete graph snapshot |
| `GET /api/runs/<run_id>/verify/<event_id>` | Independently verify a recorded event on Solana |

For example, `POST /api/runs` accepts a domain-independent request:

```json
{
  "mode": "model",
  "context": {"task": "Compare these options", "options": ["A", "B"]},
  "rounds": 3,
  "members": [
    {"name": "Reviewer", "persona": "Check assumptions and missing evidence", "context": {"budget": 100}},
    {"name": "Planner", "persona": "Propose a practical next step", "context": "Use the supplied evidence"}
  ]
}
```

`rounds` is the API's step-count field and `persona` carries member instructions.
No platform selector is needed. A retained internal `platform: "swarm"` field is
only an audit-stream namespace, not a restriction on the task or output domain.
Existing MiroFish platform streams remain readable.

The original MiroFish read APIs remain under
`/api/simulation/<simulation_id>/audit`: `/status`, `/events`, `/graph`, and
`/events/<event_id>/verify`. They can filter event reads by member, platform,
round, and cursor, and can select older runs using `run_id`.

| Project-local data | Contents |
| --- | --- |
| `.local/test-app/settings.json` | Local settings and protected AI key |
| `.local/test-app/jobs/<job_id>.json` | Non-secret progress, status, error, and retained run identity |
| `.local/test-app/runs/<simulation>/scenario.json` | Original context, mode, step count, complete member declarations and contexts, provider/model name, and run identity; no API key |
| `<test-simulation>/profiles.json` | Member names, instructions, member contexts, agent IDs, and entity UUIDs |
| `<test-simulation>/simulation_config.json` | The run's member and step configuration |
| `<test-simulation>/outputs.json` | `run_id`, original `context`, and successive `outputs`, each with originating decision ID, member ID/name, step, and arbitrary output |
| `backend/uploads/simulations/<simulation>/audit/` | Existing MiroFish audit data |
| `<simulation>/audit/audit.sqlite3` | Records, graph objects, batches, signed transactions, and receipts |
| `.local/solana/ledger/` | Self-hosted validator ledger |
| `.local/solana/payer.json` | Private local test signer |

## CLI recovery and validation

The underlying audit tools remain available from the repository root:

```bash
source scripts/project_env.sh
.local/backend-venv/bin/python -m mirofish_audit.cli check
.local/backend-venv/bin/python -m mirofish_audit.cli airdrop
.local/backend-venv/bin/python -m mirofish_audit.cli recover \
  backend/uploads/simulations/SIMULATION_ID --run-id RUN_UUID
.local/backend-venv/bin/python -m mirofish_audit.cli export \
  backend/uploads/simulations/SIMULATION_ID --run-id RUN_UUID \
  > .local/decision-graph.json
```

Recovery requires the original cluster and signer and an inactive producer. It
publishes pending records and explicitly records unknown outcomes when a producer
exited before saving the result. It does not re-execute actions or restore lost
agent runtime memory. A recovered interrupted run is labelled `recovered`, not
successfully completed.

Tests and the offline benchmark can be run with:

```bash
source scripts/project_env.sh
.local/backend-venv/bin/python -m pytest backend/tests tests -q \
  -o cache_dir=.local/cache/pytest --basetemp=.local/tmp/pytest
RUN_LOCAL_SOLANA_TESTS=1 .local/backend-venv/bin/python -m pytest \
  backend/tests/test_audit_native_integration.py -q \
  -o cache_dir=.local/cache/pytest-native --basetemp=.local/tmp/pytest-native
.local/backend-venv/bin/python scripts/benchmark_audit.py --records 1000
```

The native checks use actual OASIS/CAMEL and self-hosted Solana, with deterministic
local model fixtures. They cover Twitter, Reddit, parallel execution, interview
answer preservation, and audited/baseline model-call counts. The test suite also
checks interruption, partial batches, ledger resets, missing summaries, unknown
outcomes, graph identity, content verification, and recovery after finalization.
