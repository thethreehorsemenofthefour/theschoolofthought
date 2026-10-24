# Swarm Audit Test Suite

Give the app text or JSON input. Its orchestrator creates the swarm members and
chooses the number of steps, the swarm works through them, and the orchestrator
combines their outputs into a final result. You can inspect the orchestrator and
each member, step through their decisions, and verify their records on
self-hosted Solana.

The app uses local SQLite and a local Solana validator. In local-model mode,
model inference also runs on this machine and needs no API key or billing
account. Hosted AI providers remain optional. There is no demo mode, manual
member setup, Zep Cloud requirement, hosted database, or paid RPC requirement.
The original MiroFish seed-upload/Zep/OASIS workflow remains a separate entry
point with its own dependencies. Both use the audit storage and publication
code described here.

See [the separate inventory of changes from upstream](SOLANA_AUDIT_CHANGES.md).

## Launch and first use

From the repository root:

```bash
bash scripts/start_test_app.sh
```

Open **http://127.0.0.1:5080** and keep the launch process running.

1. Use **Local model** in **Settings** for the managed local server. No API key is
   needed. To use a hosted provider instead, select it, enter its key, and save.
2. Leave both model fields on **Automatic**, or select different models for the
   orchestrator and swarm.
3. Enter your input in **Context**, then press **Start**.
4. Inspect the generated team, final result, member decisions, and Solana receipts.

The local dependencies and pinned validator are already installed in this
checkout. The launcher and each new job prepare Solana automatically: they reuse
or start the local validator, retain its existing ledger, create a missing test
signer, and fund it through the local test-SOL faucet when needed. Solana needs
no account, service key, wallet extension, or configuration in the app.
**Check Solana** reports the local connection, signer, balance, and ledger identity.

For the managed local-model endpoint, the launcher and jobs also start the
project-local model server when needed. Model weights and server tools stay in
the repository. An already running local server is reused.

Application files, settings, tools, and ledger data stay inside this repository.
Runtime startup does not download software. On a fresh machine, first provision
the Python environment, pinned Solana tools, and the model server/weights if
using local inference. `scripts/install_local_solana.py` provides the pinned
Solana installer; `scripts/install_local_model.py` installs the checksum-pinned
CPU server and quantized model.

## Provider key and model selection

| Provider | What to enter |
| --- | --- |
| Gemini | Your Gemini API key; the endpoint is supplied |
| Another provider | Its OpenAI-compatible base URL and API key |
| Managed local model | `http://127.0.0.1:8081/v1`; no API key |
| Another local model server | Its loopback OpenAI-compatible URL and available model IDs |

One provider connection and key serve both roles. **Orchestrator model** is used
for team creation and final synthesis. **Swarm model** is used for all member
steps. Their model IDs can differ.

Gemini's endpoint is:

```text
https://generativelanguage.googleapis.com/v1beta/openai/
```

The managed local endpoint is:

```text
http://127.0.0.1:8081/v1
```

Its model is **Qwen2.5-1.5B-Instruct**, quantized as **Q4_K_M**, served by
project-local **llama.cpp** with the ID `local-qwen-1.5b-q4`. Qwen's weights use
Apache 2.0 and llama.cpp uses MIT. The model has 1.5 billion parameters; its
GGUF weights are about 1.12 GB. Inference stays on this machine.

The managed server exposes one model ID, so both roles use that model by default.
Separate role-model selections still work when an endpoint serves multiple
models. Both roles share the same provider endpoint; to use another local server,
change **Base URL** and select IDs that it serves.

Saving a configured key or pressing **Refresh models** requests the provider's
available model IDs. The two model fields offer those IDs and also accept a
manually entered ID. Loading the page does not contact the AI provider.

Blank model fields mean automatic selection when a run starts. The app discovers
the provider's IDs, excludes obvious non-text models, and prefers the advertised current Flash
alias for Gemini. Both blank fields use that selection; an explicit field keeps
its chosen ID. If a provider cannot list models, enter supported model IDs
manually. A listed model still needs generation access and available quota on
your provider account. Requests use OpenAI-compatible chat completions with
JSON-object responses.

Keys are saved in `.local/test-app/settings.json` with owner-only permissions and
are ignored by Git. The read API returns only a key-presence flag. Saved key-field
credentials are excluded from run files and graph exports. A blank key field
retains the saved key for the same provider and endpoint. Changing either clears
the previous key unless you supply a replacement.

## What happens after Start

The Context field accepts any text or JSON. Valid JSON is parsed without coercing
values such as `null`, `false`, or `0`; other input stays text. The app does not
require a platform, social action, industry, or domain-specific output shape.

1. **Prepare.** Check the self-hosted validator, signer, and funding, start the
   managed local model when selected, then resolve the two model IDs.
2. **Plan.** Ask the orchestrator to create the smallest useful team and choose
   its steps from the original context. The plan includes member names,
   instructions, optional member-specific context, and a positive step count.
3. **Create the swarm.** Assign stable run-local agent IDs and entity UUIDs.
   Record the orchestrator's explicit planning explanation and the actual
   member declarations, then wait for those records to finalize on Solana.
4. **Run the members.** Each member receives the original context, its own
   instructions/context, and all outputs from earlier steps. Members within a
   step can run concurrently. The next step waits for that step's complete audit
   records to finalize.
5. **Combine results.** Ask the orchestrator to synthesize the collected member
   outputs. Record its output and concise explanation, then finalize the final
   records and run manifest before reporting completion.

The normal model-call count is **2 + members × steps**: one planning request,
one request per member per step, and one final synthesis. Explanations travel
with their decisions; there is no later request to reconstruct a member's
reasoning. A failed or stopped run may make fewer calls. Provider model-list
requests are separate from generation calls.

The planner chooses team size and steps without a fixed app-level maximum. AI
context limits, local resources, and technical record sizes still apply. HTTP
requests are limited to 8 MiB; each canonical audit event is limited to 1 MiB.
Accepted content is never truncated. Invalid plans fail explicitly instead of
silently creating a fixed fallback team. The app does not impose its own fixed
output-token budget.

A decision returns arbitrary JSON output together with a concise
`decision_summary`, a nonempty `selection_reasons` list, and a
`salient_observations` list. Optional action labels and arguments describe the
returned data. They do not execute shell commands or external domain tools.

Jobs show preparation, planning, member progress, synthesis, model-call counts,
and publication waits. **Stop** interrupts active work and retains all recorded
data and pending publication. A failed or interrupted run is not labelled as a
successful audited run.

## Inspect the results and decisions

The workspace uses MiroFish's graph-and-inspector layout. **Graph**, **Split**,
and **Inspector** choose the visible panes. **New run**, **Settings**, and
**Activity** open compact control panels; run history stays in the run selector.
On narrow screens the panes stack. Graph nodes and decision buttons support
keyboard selection.

**Final result** shows the synthesized output when recorded. The workspace exposes the
original context, publication status, and run details. The details include the
selected role models, planned steps, swarm size, run identity, ledger genesis,
signer, record counts, and errors when present.

Select **Orchestrator** to inspect team creation and final synthesis. Select a
spawned member to inspect its instructions, individual context, identity, model,
and counts of decisions and outcomes. Swarm-member counts exclude the
orchestrator. Recorded declarations take precedence over later edits to local
scenario/configuration files.

Planning decisions show the summary, stated reasons, generated member names and
instructions, and applied step count. Complete plan JSON and record metadata
remain available under **Record details**. Member outputs remain complete;
input context and receipts can be expanded separately.

Use **First**, **Previous**, **Next**, and **Last**, or left/right arrow keys when
focus is outside an editable or scrollable field. The selected decision remains
selected as live updates arrive. Click a graph node or focus it and press
Enter/Space to open that decision.

| Available information | Meaning |
| --- | --- |
| Final result | The orchestrator's synthesis output; may be any JSON value |
| Team creation | The orchestrator's accepted plan and actual spawned member declarations |
| Decision summary | A concise explicit explanation supplied with the decision |
| Selection reasons | The member's main stated reasons |
| Salient observations | Explicitly reported facts, uncertainty, and other considerations |
| Input context | Original input, individual member context, and prior outputs actually supplied |
| Output | The complete arbitrary JSON or text output |
| Model and role | Which configured role/model produced the decision |
| Action and arguments | Descriptive metadata, including orchestrator creation/synthesis actions |
| Outcome | Captured result and success/failure when known |
| Unknown outcome | Execution may have been interrupted; success is not asserted |
| Step, timestamp, sequence | Position in the run and recorded UTC time |
| Agent ID and entity UUID | Stable joins between members, decisions, and graph objects |
| Event ID | SHA-256 identity of the complete canonical record |
| Previous event ID | The preceding record for the same member and stream |
| Context parent IDs | Originating decision IDs for prior outputs supplied as input |
| Publication receipts | Solana signatures, receipt states, batches, and slots when available |
| Raw JSON | The complete record and its available linked information |

Member `input_context` contains `context`, `member_context`, and `prior_outputs`.
Each prior output includes its originating event ID, member ID/name, step, and
complete output. All earlier-step outputs are included without truncation.

The explanations are self-reported, high-level decision summaries. The suite
does not extract provider-internal reasoning or private chain-of-thought.
Original MiroFish runs can expose social actions and referenced objects in their
existing schema; absent context/output fields are shown as unrecorded.

Earlier synthetic development runs are hidden from the app's run/job listings.
Their original files and anchored history are preserved; this does not remove
ledger data. New runs always use configured models.

## Graph exports and later sentiment analysis

The on-screen graph groups decisions by member and step, including the
orchestrator. The full graph export includes all recorded nodes, relationships,
inputs, outputs, outcomes, manifests, and publication receipts. The visible graph
may be capped for readability; the export remains complete.

A snapshot contains `schema_version`, run identity, sequence boundary, `nodes`,
typed `edges`, and `publications`. Authorship identifies the producing member;
`precedes` edges show order; outcome links associate captured results with their
decisions. Team-creation records retain the actual member declarations, with
`spawned` edges from the planning decision to the created agent nodes.
`context_input` edges connect prior decision IDs to decisions supplied with those
outputs. These links show dataflow, not proof that a model relied on every value.
Imported MiroFish runs can additionally include interaction targets.

Text is retained without invented sentiment labels. A later sentiment analysis
can join its own scores and model/version metadata to `event_id`, agent ID, and
entity UUID without modifying anchored records.

## Solana verification and persistence

The app uses `http://127.0.0.1:8899` and
`.local/solana/payer.json`. This is a self-hosted test validator with test SOL;
it is not Solana mainnet and has no real SOL funding requirement. The signer
is created locally with owner-only permissions and is separate from an AI key.

**Verify on Solana** independently reads signed transaction data, checks the
signer and transaction result, reconstructs all Memo chunks, and compares the
recovered content against the record's SHA-256 identity.

| Verification result | Meaning |
| --- | --- |
| `verified` | Matching content recovered from successful finalized transactions |
| `pending` | Complete finalized publication is not yet available |
| `mismatch` | Retrieved identity, signature, or content does not match |
| `unavailable` | Required RPC transaction history cannot currently be retrieved |

Complete accepted records are stored in SPL Memo transaction data using lossless
zlib/base64 encoding. SQLite keeps immutable records, graph projections, receipts,
and signed bytes saved before submission. Missing explanations, oversized records,
or persistence failures prevent silent advancement with incomplete capture.

The publisher uses bounded batches and four outstanding transactions. Ambiguous
submissions reuse saved signed bytes. Processed or confirmed transactions wait
for finality without needless rebroadcast. Expired transactions are replaced only
after expiry, historical status, retained-history, and cluster-identity checks.

Preserve the audit directories and validator ledger together. Resetting the local
validator changes its identity and is not a recovery method. While recording,
use SQLite's backup API or stop the producer before copying its database/WAL.
Pruned transaction history can leave readable local records whose independent
verification reports `unavailable`.

Automatic setup pins the ledger genesis, validator identity, signer, and genesis
file fingerprint in `.local/solana/identity.json`. It refuses a changed or missing
original ledger/signer rather than silently replacing existing audit history.

Managed startup disables automatic block cleanup using the pinned validator's
maximum supported shred threshold. An owned validator with the old pruning
setting is shut down through its admin RPC and restarted on the same ledger.
The ledger can grow, so preserve it and its backups and keep sufficient disk
space. Older development blocks already removed by the previous default cannot
be restored; their local audit records remain readable.

## APIs and saved files

The local app accepts same-origin JSON writes and provides:

| Route | Function |
| --- | --- |
| `GET /api/settings` | Non-secret provider/model settings and key-presence flag |
| `POST /api/settings` | Save the shared provider/key and separate role-model choices |
| `POST /api/models` | Discover model IDs using the saved provider connection |
| `POST /api/solana/check` | Prepare/check the local validator, signer, and balance |
| `GET /api/runs` | List visible audit runs and jobs |
| `POST /api/runs` | Start an orchestrated model run |
| `GET /api/jobs/<id>` | Job progress and retained run identity |
| `POST /api/jobs/<id>/stop` | Request a stop |
| `GET /api/runs/<run_id>` | Run details, final output, and members |
| `GET /api/runs/<run_id>/decisions` | Chronological member decisions and linked outcomes |
| `GET /api/runs/<run_id>/events` | Raw audit events |
| `GET /api/runs/<run_id>/graph` | Complete graph snapshot; `?download=1` downloads it |
| `GET /api/runs/<run_id>/verify/<event_id>` | Independent Solana verification |

Start a run with:

```json
{"context": {"task": "Compare these options", "options": ["A", "B"]}}
```

An optional positive integer `rounds` overrides the planner's step count for API
callers. The original model plan is retained alongside the applied step count;
the requested override is recorded with the planning input. The browser leaves
the count to the orchestrator. Manual `members` and `mode` fields are rejected.
The internal `platform: "swarm"` field is an audit-stream namespace, not a task
restriction.

Settings accept `provider`, `llm_base_url`, `llm_api_key`,
`orchestrator_model`, and `swarm_model`. The API also supports
`clear_llm_api_key: true`; saved credentials are never returned by reads.
Solana RPC/signer settings are managed automatically rather than accepted from
this settings API.

The original MiroFish audit APIs remain under
`/api/simulation/<simulation_id>/audit`: `/status`, `/events`, `/graph`, and
`/events/<event_id>/verify`, with existing member/platform/round/cursor filters
and older-run selection through `run_id`.

| Project-local data | Contents |
| --- | --- |
| `.local/test-app/settings.json` | Shared provider, role-model preferences, and protected API key |
| `.local/test-app/jobs/<job_id>.json` | Non-secret progress, selected models, errors, and run identity |
| `.local/test-app/runs/<simulation>/scenario.json` | Original context, accepted team/steps, role-model names, and run identity |
| `<simulation>/profiles.json` | Generated member declarations, contexts, IDs, and UUIDs |
| `<simulation>/simulation_config.json` | Generated member and step configuration |
| `<simulation>/outputs.json` | Run identity, original context, successive member outputs, and `final_output` / `final_decision_id` when recorded |
| `<simulation>/audit/audit.sqlite3` | Immutable records, graph objects, batches, signed transactions, and receipts |
| `backend/uploads/simulations/<simulation>/audit/` | Existing original MiroFish audit data |
| `.local/solana/ledger/` | Persistent self-hosted validator ledger |
| `.local/solana/payer.json` | Private local test signer |
| `.local/solana/identity.json` | Pinned ledger, validator, and signer identities |
| `.local/models/qwen2.5-1.5b-instruct-q4_k_m.gguf` | Quantized local model weights |
| `.local/models/QWEN_APACHE_LICENSE` | Qwen model license |
| `.local/tools/llama.cpp/llama-b11856/llama-server` | Project-local inference server |

## Recovery and validation commands

From the repository root:

```bash
source scripts/project_env.sh
.local/backend-venv/bin/python -m mirofish_audit.cli check
.local/backend-venv/bin/python -m mirofish_audit.cli airdrop
.local/backend-venv/bin/python -m mirofish_audit.cli recover \
  .local/test-app/runs/SIMULATION_ID --run-id RUN_UUID
.local/backend-venv/bin/python -m mirofish_audit.cli export \
  .local/test-app/runs/SIMULATION_ID --run-id RUN_UUID \
  > .local/decision-graph.json
```

Recovery requires the original cluster and signer and an inactive producer. It
publishes pending records and records unknown outcomes when a producer exited
before saving a result. It does not re-execute actions or resume lost model
memory. An interrupted run recovered this way is labelled `recovered`.

```bash
source scripts/project_env.sh
.local/backend-venv/bin/python -m pytest backend/tests tests -q \
  -o cache_dir=.local/cache/pytest --basetemp=.local/tmp/pytest
RUN_LOCAL_SOLANA_TESTS=1 .local/backend-venv/bin/python -m pytest \
  backend/tests/test_audit_native_integration.py -q \
  -o cache_dir=.local/cache/pytest-native --basetemp=.local/tmp/pytest-native
.local/backend-venv/bin/python scripts/benchmark_audit.py --records 1000
```

The native integration cases exercise actual OASIS/CAMEL runners and self-hosted
Solana with local model fixtures. They cover the original Twitter, Reddit,
parallel, and interview paths. Fixtures remain test-only; the app has no synthetic
run mode. Model-provider, orchestration, interruption, graph, verification, and
recovery regression tests run in the standard suite. Observed validation results
are recorded in the separate change inventory.
