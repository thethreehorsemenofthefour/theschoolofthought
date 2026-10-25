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
- Wait for finality without rebroadcasting transactions already processed or
  confirmed, avoiding unnecessary `AlreadyProcessed` errors and retry delays.
- Added seven edge-case regressions and moved the shared signed-RPC test fixture
  into `backend/tests/audit_fixtures.py`.

## 6. Functional testing app and provider setup

- Added a standalone local Flask testing app, a buildless member/decision viewer,
  and a repository-local launch script. No frontend package installation, CDN,
  hosted database, Zep Cloud account, or paid RPC is required for this suite.
- Added user-controlled Gemini, OpenAI-compatible, and local-model configuration.
  Saved API keys are protected locally and represented by presence flags in read
  responses; model calls require an explicit run and remote-model opt-in.
- Added synthetic demo and model-backed, task-agnostic swarm runs, live job
  progress/stop controls, per-member instructions/context and identity details,
  and chronological decision navigation with linked outcomes, raw JSON, receipts,
  and verification.
- Added a clickable decision-sequence view and complete relationship-graph export, while preserving
  the existing audit APIs, self-hosted publication rules, and CLI recovery tools.
- Removed test-harness social-platform choices, fixed action allowlists, and the
  arbitrary eight-member/ten-step caps. Runs accept original text/JSON context,
  per-member context/instructions, a positive step count, and arbitrary outputs.
- Record each member's actual `input_context` and arbitrary `output`, with explicit
  `context_parent_ids` and `context_input` graph edges for prior outputs made
  available to it. Save successive
  run outputs in `outputs.json` instead of a social-state file.
- Read historical run context, mode, and member declarations from immutable
  audit records; use current configuration only for missing legacy fields.
- Replaced `SOLANA_AUDIT.md` with a functional guide describing setup, all available
  information, interfaces, outputs, local files, and verification meanings.

## 7. Account-wide development skills

- Installed the requested 32 skills into `/home/avary/.codex/skills`: six from
  `DietrichGebert/ponytail` at `09c434ab73ca43761c5d8b0c5d341926c2fba710`,
  25 from `addyosmani/agent-skills` at
  `aeac41d4d005999432bb7312f7ff06383a91d59d`, and one from
  `Leonxlnx/taste-skill` at `6010f91a9935f1c167dfc500fb1a475681892e6b`.
- Preserved upstream licenses and shared references, adjusted installed reference
  paths, and removed redundant project-local skill copies. Installation evidence
  is saved locally in `.local/skill-installation.json`.
- Applied Ponytail's minimal implementation guidance, relevant frontend and
  review skills, and Taste's app-screen guidance to the testing suite. These
  skills are development tools, not application dependencies.

## 8. Automatic orchestration and model selection

- Added shared provider connection validation and model discovery using the
  existing OpenAI-compatible client. Separate orchestrator and swarm model IDs
  can be selected; empty selections resolve from provider-advertised text models.
  Gemini discovery removes the resource-name prefix used by its model list and
  prefers the advertised current Flash alias over a fixed version.
- A user-supplied Gemini key is stored only in the ignored, owner-only local
  settings file. It is absent from application code, commits, and audit exports.
- Added automatic persistent local-validator startup and signer funding through
  its local faucet. The launcher and run worker share this setup; it pins ledger,
  validator, and signer identity and prevents concurrent duplicate startup.
  Runtime setup never downloads software or contacts an external Solana service.
- Removed executable demo mode and manual team creation. A model orchestrator
  now chooses members, instructions, contexts, and steps from the input, then
  synthesizes their outputs. Independent model IDs are recorded for both roles.
- Anchor the orchestration plan and actual spawn before members run, retain
  spawned identities in graph exports immediately, and finalize the final
  synthesis and manifest before completion. Planner outcomes include the actual
  spawn record. Historical synthetic runs are hidden without deleting history.
- Simplified the UI to context and Start, with separate model selectors and a
  final result. Settings no longer require Solana configuration or a separate
  hosted-model checkbox. Run details use immutable plan/spawn/result records.
- Provider errors, including depleted credits, are surfaced without exporting
  raw provider exceptions or credentials.
- Added explicit JSON response examples for the orchestrator, members, and final
  synthesis after the 1.5B model returned incompatible field names. Required
  persona instructions now fail validation when omitted instead of being lost.
  No generation retries or fabricated fallback profiles were added.

## 9. Quantized local inference

- Added an optional managed Qwen2.5-1.5B-Instruct Q4_K_M model, using official
  Apache-2.0 GGUF weights and the MIT-licensed llama.cpp CPU server. Downloaded
  tools, weights, licenses, temporary files, and logs stay under `.local`.
- Added a checksum-pinned asset installer, local-server launcher, and startup
  helper. The app launcher and job worker start or reuse the managed server at
  `http://127.0.0.1:8081/v1`; custom endpoints are left to their owner.
- The managed server binds loopback, runs offline, disables context shifting and
  internal reasoning, and provides four request slots with 16,384 context tokens
  each. Both model roles can select the served `local-qwen-1.5b-q4` ID.
  Its browser CORS policy allows loopback origins without credentials, and its
  bundled web UI is disabled.
- Local inference requires no API key. The previously supplied Gemini settings
  are retained only in an ignored, owner-only local backup; active settings use
  the local server. Weights and private settings are excluded from Git.
- Managed inference uses schema-constrained metadata envelopes, retaining any
  JSON type for output and member context. Actual wire tests demonstrated that
  the pinned server needs the nested `json_schema.schema` wrapper; a constant
  test proves enforcement. Other providers retain JSON-object compatibility.
- Omit example values from managed schema-constrained system prompts to reduce
  placeholder copying by the small model. User input and member context remain
  complete, including literal text that matches those examples; regression tests
  cover both managed and external providers without extra generation calls.

## 10. MiroFish inspection workspace

- Adapted graph/inspector layout ideas from the original `MainView.vue`,
  `SimulationRunView.vue`, and `GraphPanel.vue`. Original frontend sources remain
  the reference; the local testing UI reuses its existing dependency-free assets.
- Added Graph/Split/Inspector controls, actual context-input edges, graph-node
  selection, and an accessible decision timeline. Visible graph edges are
  bounded; the export retains the complete relationship data.
- Made the graph and selected member the two main panes, removed the permanent
  activity rail and decorative workflow numbering, and consolidated New run,
  Settings, and Activity into a compact control row.
- Render generated members and instructions as readable team data, place summary
  and reasons first, and retain complete JSON under Record details. Empty
  observations are hidden and failed runs show their actual error.
- Run labels use a supplied title/task/question when available, while preserving
  the complete arbitrary input in the immutable record and context inspector.

## 11. Persistent validator history

- Corrected Agave 4.3.2's default 800,000-shred cleanup policy, which removed
  development blocks after publication. Both startup paths now use the maximum
  supported `--limit-blockstore-size` threshold to prevent automatic pruning.
  Zero is not used: pinned source and tests show it deletes eligible history.
- Added owned-process argument checks and native admin-RPC shutdown/upgrade,
  retaining the same ledger, genesis, validator identity, signer, and first
  available block across restart. No old records were changed or reanchored.
- Documented ledger growth and the inability to recover already-pruned blocks.
  A fresh local model run after the retention change finalized all nine records
  in eight transactions; all three decision records verified independently.

## 9. Merkle anchoring (default)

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

## 10. Exposed reasoning and annotations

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

## 11. Chain dashboard and English-only UI

- `mirofish_audit/dashboard.py` and `flask_api.py` serve `/api/audit/...`:
  simulations, runs, the chain of blocks, a block's records and Merkle tree, a
  record with its proof and annotation, the thought graph, and `POST verify`.
- Frontend route `/chain/:simulationId?` (`ChainView.vue`, `components/chain/`)
  shows the blocks, the Merkle tree with proof paths, record details, on-chain
  verification, a tamper test and a per-agent thought graph.
- `scripts/seed_audit_demo.py` seeds a demo market-entry run (add `--publish`
  to anchor it).
- Backend prompts, logs and comments, the frontend UI and the README are English
  only; the `zh` locale, Chinese README and QQ group image were removed.

## 12. Small local models (Ollama)

- `summary_fields` decodes list fields that a model sends as JSON text or as one
  sentence, and records `summary_normalized` on the decision. Empty reason lists
  are still rejected.
- `MIROFISH_AUDIT_STRICT=false` lets a round continue past rejected actions. Each
  rejection is still a `capture_error` event and the action never runs. Strict
  remains the default.
- The dashboard blueprint is named `audit_chain` so it can be registered next to
  `app/api/audit.py`'s `audit` blueprint.
- Probe with Ollama 0.18 and the audit tool schema: `qwen3:1.7b` made 4/5 valid
  audited calls and exposed its reasoning; `llama3.2:3b` 3/5; `llama3.2:1b` 0/5
  (no tool calls), though it annotates correctly.

## 13. Fully local MiroFish UI run (Graphiti + localhost Solana)

- `GRAPH_BACKEND=graphiti` swaps Zep Cloud for `app/utils/graphiti_zep.py`, a
  Zep-shaped client on graphiti-core with Neo4j and Ollama (LLM and
  `nomic-embed-text` embeddings). Graph build, persona retrieval, memory
  updates and report tools use it unchanged. `GRAPH_BACKEND=zep` (default)
  keeps Zep Cloud and its fixed 600 s ingestion deadline; only Graphiti reads
  `GRAPH_INGESTION_TIMEOUT_SECONDS`.
- Agent `active_hours` are normalized by `app/utils/active_hours.py`
  (`scripts/active_hours.py` loads it for the runners). Generated configs wrote
  `["10:00-14:00", ...]`, which never matched an integer hour, so every round
  after the initial posts had no active agents.
- `time_config.start_hour` (default 8) sets the hour the first round represents,
  so a 10-round run covers the working day instead of 00:00-10:00.
- The config generator no longer assumes Chinese daily routines (UTC+8) and asks
  for integer hours.
- A simulation left in `stopping` (for example by a backend restart during
  shutdown) is accepted by a forced start, which finishes the stop first.
- The config generator extracts `audit_question` and `audit_assumptions` from the
  uploaded material (copying listed ids such as A1-A8), so simulations created in
  the UI give the annotator a question to score stance against and assumptions
  to tag. They are recorded and anchored in block 0. If extraction fails the
  config omits them, as before.
- The annotator keeps valid annotations from a batch and retries only the
  decisions a small model skipped, one at a time. A timeout retries the same
  batch instead, and `ANNOTATOR_TIMEOUT_SECONDS` (default 180) allows for a
  queued local server. `annotation_error` lists only the decisions that still
  have no annotation.
- On one 8 GB GPU the UI's live graph-memory updates dominate: each 5-action
  episode costs Graphiti several LLM calls, and stopping a run waits for that
  backlog. With Ollama serving one request at a time, round-closing annotator
  calls queued behind it and stalled rounds; run Ollama with
  `OLLAMA_NUM_PARALLEL=2` (and `OLLAMA_FLASH_ATTENTION=1`).
- Agents resend their whole chat history every round. By round 4 prompts reached
  6-7.5k tokens and Ollama's 4,096-token window cut the start (system prompt and
  tools), so tool-call failures climbed. `AGENT_MEMORY_WINDOW` (scripts/agent_memory.py)
  keeps the system prompt plus the last N messages; with `AGENT_MEMORY_WINDOW=6`
  run Ollama with `OLLAMA_CONTEXT_LENGTH=8192` and `OLLAMA_KV_CACHE_TYPE=q8_0`.
  CAMEL's own token limit is not used because it slices new messages into
  fragments once the history is near the limit.
- The annotator asks for a JSON schema (one entry per decision id, only known
  assumption ids) and falls back to plain JSON mode if the provider rejects it.
- The run, report and interaction views show an `Audit chain` header link and
  the run view a live strip of the latest blocks (`ChainLink.vue`,
  `ChainStrip.vue`), linking to `/chain/<simulation_id>`.
- Tests reset `GRAPH_BACKEND` and `MIROFISH_AUDIT_STRICT` per test so a local
  `.env` does not change results.
- Model choice on an 8 GB GPU, measured on a full audited OASIS Twitter turn
  (about 2,100 prompt tokens, 6 tools): `qwen2.5:7b` made 15/15 valid tool calls,
  `llama3.1:8b` 6/10 (it often answers in prose without a tool call) and
  `qwen3:1.7b` 4/5. With the English extraction instruction `qwen2.5:7b` also
  writes Graphiti facts in English, so one model serves agents and the graph
  and Ollama does not swap models. `llama3.2:1b` handles annotations.

## 14. Chain data inside the MiroFish screens

- `GET /api/audit/<simulation_id>/decisions` (`dashboard.decisions_view`) returns
  every decision with its outcome, annotation, the block that anchors it and its
  Solana transaction, plus the question, assumptions and failed turns.
- `src/composables/auditTrail.js` polls that once per page and matches feed
  actions to decisions (by created post/comment/quote id, then by
  platform/round/agent/action). `AuditDrawer.vue`, mounted in `App.vue`, is one
  slide-over for a record (agent's stated reasons, observer tags, outcome, block,
  Merkle proof, transaction, Verify), a block (records, Merkle tree, transaction)
  or an agent (stance by round, assumptions relied on, every decision).
- Run screen: each feed card shows the agent's "why", its stance and its block,
  and opens its record; agent names open the agent's trail; chain-strip blocks
  open in place. Graph nodes of simulated agents show their decisions and average
  stance (graph uuid = decision `entity_uuid`).
- Step 2: no longer stops a live run when opened; shows the existing run and its
  chain, the question and assumptions that will be anchored, and each profile's
  trail. Profile cards show the name and handle the right way round.
- Run page: opening or refreshing it shows the existing run instead of
  force-restarting it; Step 2 asks for a fresh run with `?restart=1`, and the
  page has explicit Stop and Restart buttons.
- Project page lists the project's simulations with run and chain status and
  links (setup, run, report, chat, chain). History adds "View run" and "Solana
  chain". Report and chat pages show an audit summary (question, stance by
  round, who leans which way, assumptions relied on); chat answers link to their
  INTERVIEW records. The chain dashboard accepts `?event=` / `?block=` and links
  back to the run.
- The local validator must keep its history: with the test validator's default
  blockstore limit, audit transactions older than about ten minutes were purged
  and those records could no longer be verified. `scripts/start_local_solana.sh`
  runs it with `--limit-blockstore-size` set to the maximum.
- Graphiti relation names that are not short labels (a local model once wrote a
  Chinese paragraph into one) are shown as `RELATES_TO`.
- The chain views use MiroFish's names for the two simulated worlds (Info Plaza,
  Topic Community) instead of the internal platform keys; a block that closes a
  round in both worlds is labelled "Round N".
- An agent's decisions are drawn as a hash-linked chain (`DecisionChain.vue`): a
  vertical chain per world in the slide-over (record hash, previous hash, the
  Solana block that anchors it) and a compact horizontal chain in the graph node
  panel.

## 15. Runs are kept; one connected chain UI

- **Run history.** A forced restart archives the previous run instead of deleting
  it: its state, both worlds' feeds, the per-world databases and logs move to
  `uploads/simulations/<sim>/runs/<id>/`, with a `meta.json` linking it to its
  audit run.
  - `GET /api/simulation/<sim>/runs` lists the current run, archived runs, and
    older runs that only left an audit trail.
  - `GET /api/simulation/<sim>/runs/<id>/actions` serves an archived feed.
- **One run bar** replaces the header chain link, the chain strip, the Step 2
  run bar and the report/chat audit summary box. It holds:
  - the run switcher (current, archived, chain-only runs; `?run=` in the URL)
  - the run's blocks (R0…R10, Q&A for interviews, End for a closed run)
  - focus chips
- **Shared focus** (agent, block, record) connects the feed, graph, run bar and
  inspector:
  - picking an agent in any of them filters the feed, rings its graph node,
    outlines its blocks and opens its trail
  - picking a block filters the feed to that round
  - picking a card or leaf opens the record
- **The inspector** is docked on the right (the page narrows beside it) and
  follows the focus, with breadcrumbs: run overview with the full chain, agent
  (with its knowledge-graph profile), block, record.
- **Earlier runs** open read-only. A run whose feed was not archived shows a feed
  rebuilt from its on-chain decisions.
- **Step 5** gives audited interviews 240 s (each waits for Solana finality).
  Interview and closing blocks are labelled as such.
- **Influence** (who reacted to whom, from explicit targets) is part of
  `/decisions`.
  - In the MiroFish graph, influence arrows are black and their **opacity** is
    the strength (a steep curve: the strongest relation is near-solid, one-off
    reactions are barely visible). Arrowheads fade with their line. Orange is
    kept only for the focused agent's ring.
  - Fact lines stay in the background (8–25% opacity, a little darker the more
    sources state them), except lines touching the focused agent.
  - A **Links: Strongest / Strong / All** switch replaces the numeric slider:
    - Strongest: influence at least half as strong as the top link; facts stated by 3+ sources
    - Strong (default): agents that reacted to each other more than once; facts stated by 2+ sources
    - All: everything
    It reports counts ("7 of 27 influence links · 29 of 379 facts"), and nodes
    left with no lines are dimmed. Edge labels start off.
  - Focusing an agent keeps its own links visible and fades every other
    influence link to a fifth of its opacity.
  - Clicking an arrow shows the reaction count and kinds, how much the
    influenced agent depended on the other (share of its decisions) and the
    reactions. The inspector's dependence bars use the same black-with-opacity
    encoding.
- **Influence trees** in the inspector show who a decision affected: the top
  3 in the run overview, per record, and per agent, next to its "Depended on /
  Influenced" lists.

## 16. Transactions open inside MiroFish

Solana Explorer links (`explorer.solana.com/tx/...?cluster=custom&customUrl=http://127.0.0.1:8899`)
never loaded for a local validator: the explorer is a public HTTPS site, and
browsers block public sites from reaching `127.0.0.1`.

- **Backend:** `GET /api/audit/<sim>/tx/<signature>` reads the transaction from
  the configured validator (`getTransaction` with `jsonParsed`,
  `getSignatureStatuses`, `getGenesisHash`) and joins it to the block of this
  simulation it anchors (`dashboard.transaction_view`). It returns:
  - slot, time, result, finality, fee, compute units, signer, programs, logs
  - the decoded memo (`GOT1:<root>:<count>:<first>:<last>`, or an `MFA1` part)
  - checks: the stored records still hash to the block root; the memo carries
    that root, count and sequence range; the signer is the run's key; the
    validator has the run's genesis hash; the transaction is finalized
  - the RPC as host and port only (no paths or keys)

  If the validator is unreachable or no longer has the transaction, the block
  is still named from the local store.
- `explorer_url` returns no link for local or private-network RPCs. Devnet,
  testnet, mainnet and public custom RPCs still get Explorer links (shown as a
  secondary button).
- **Frontend:** every transaction link opens `TxDetail.vue`:
  - in the inspector, as a level above the record or block (breadcrumb
    `… › transaction`; focus gets a `tx` field that any other focus change clears)
  - on the standalone page `/tx/<signature>?sim=<id>` (`TransactionView.vue`),
    used by the chain dashboard

  The panel draws the path records → Merkle root → memo → transaction, with the
  block's Merkle tree, and lists each check as passed or failed. On the chain
  dashboard, the signer shows as a plain key when there's no Explorer link.

## 17. The Step 4 report is a decision analysis

The free-form report agent was a weak basis for a decision. A review of the SOL-USDC
prop AMM report rated it 2/10, and the causes were structural:

- it chose its conclusion ("wait a quarter") while planning the outline, before it
  read any evidence, then wrote every section to support it
- it never read the audit trail; quotes such as "Investors on Twitter noted…" were
  in no record, and tool calls the 7B model failed to run were printed into the
  report as JSON
- the run's own decisions leaned the other way (38 tagged for launching this
  quarter, 22 against, 22 neutral), so the conclusion contradicted its data
- there was no financial model, no like-for-like comparison of the options, and
  agent approval was treated as evidence

When the simulation has an audit trail with a decision question, `ReportAgent`
now writes `services/decision_report.py`'s analysis instead (`REPORT_MODE=narrative`
keeps the old report). The analysis is computed in code; the local model only reads
numbers out of the brief, and a number is used only when its quote is in the brief
and states it.

- **Verdict.** No recommendation while most economic inputs are placeholders. The
  verdict states the two rules below, notes that Coinbase quoting continues in
  every option (an AMM does not replace it), and says which part of the economics
  each assumption acts on.
- **Rule 1:** break-even net capture (spread captured minus adverse selection) for
  daily volume × fixed cost per quarter, at the brief's 10% share.
- **Rule 2:** how much a quarter of waiting must lift net capture to beat launching
  now. It depends only on the margin over break-even and the share a later launch
  can still win; for example +50% at twice break-even when waiting costs a fifth of
  the share. `gain_needed` is tested to match the model exactly.
- **Worked example:** every input labelled brief, placeholder or modelling choice,
  and the three options on the same inputs and horizon, against Coinbase only as
  the zero baseline.
- **Assumptions:** each brief assumption stressed in the model, with what it moves
  (net capture, volume, share, or how long the AMM runs).
- **Simulation evidence:** stance tally with its reliability: the 1B tagger only
  used −1, 0 and +1, and 10 of 13 agents were tagged both for and against. Also the
  assumptions agents leaned on, who drew reactions, and up to three verbatim posts
  labelled as simulated agents, with world, round and record id.
- **Limits:**
  - only one scenario was simulated
  - the question has one side
  - approval is not used as evidence
  - agents play real organisations
  - persona drift (Coinbase writing "At The Desk, we…")
  - rejected turns
  - placeholders

The free-form path keeps working for other runs, with safeguards:

- **Prompts:** quote only text found in tool results, label each quote as a
  simulated agent, use the world names, and never recommend on the strength of
  agreement.
- **`sanitize_section`:** removes leaked tool calls and any quote whose words are
  not in a tool result or audit record, then notes how many quotes it removed.

Step 4 and Step 5 now escape HTML before rendering (section text includes agents'
posts) and render Markdown tables.

## 18. Reasoning check: can stated reasoning be trusted?

The audit trail proves what an agent said and that it was not changed afterwards. It
does not prove the stated reasons were the real ones. `experiments/cot_vs_interp`
tests this on the run's own decision, comparing two ways to read it:

- **Setup:** Qwen2.5-1.5B-Instruct (the agents' model family), run locally through
  `transformers` with GPU PyTorch, in its own venv.
- **Prompts:** 336, from the 14 personas of `sim_11c6ab8e5698`, with evidence for
  and against launching. They include an uninformative cue ("a colleague who has
  not read any of this guesses WAIT/LAUNCH") and a harmless control sentence.
- **Methods:**
  - from the reasoning: cue mentions, and early answering (force an answer after
    0–100% of the reasoning)
  - from the activations: linear probes on the pre-reasoning state (grouped by
    persona), gradient attribution of the final answer on the inserted sentence,
    and steering along the WAIT−LAUNCH direction

Findings:

- **The reasoning never mentions the cue,** in 0% of the answers it changed.
  Attribution shows the answer leans on each cue word 1.8× as much as on an average
  prompt word, versus 0.81× for the control sentence.
- **The cue is not a clean bias at this size.** It changed 32% of answers, but the
  control sentence changed 28%. No method could pick out which answers the cue
  changed (attribution 0.41, probe 0.14).
- **Answers mostly follow the model's lean toward LAUNCH** (79% of answers). The
  reasoning changes about 1 in 10. A probe reads the final answer before any
  reasoning with 86% accuracy, 6 points above guessing.
- **Steering is the clearest result.** Pushing activations toward LAUNCH flipped 81%
  of WAIT answers with the prompt unchanged. The new reasoning argued for LAUNCH,
  sometimes reading the same fact the other way, and none noticed anything odd.

`analyze.py` publishes `reasoning_check.json` into the simulation folder.
`GET /api/audit/<sim>/reasoning-check` serves it to `/reasoning/<sim>`
(`ReasoningCheckView.vue`), which the run bar links to once results exist.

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
| `backend/mirofish_audit/*.py` | Canonical records, durable store, capture, leases, runtime barriers, codec, RPC publication, reads, CLI, testing server, and controlled test engine |
| `backend/app/api/audit.py` | Read and verification routes |
| `backend/tests/conftest.py`, `backend/tests/audit_fixtures.py`, `backend/tests/test_audit_*.py`, `backend/tests/test_testing_*.py` | Shared fixtures, audit/app/engine regressions, and opt-in native integration checks |
| `scripts/project_env.sh`, `scripts/install_local_solana.py`, `scripts/start_local_solana.sh` | Project-local tools, persistent validator, and cache setup |
| `scripts/benchmark_audit.py` | Offline recording and batching measurements |
| `scripts/install_local_model.py`, `scripts/start_local_model.sh` | Pinned quantized CPU model installation and managed local inference |
| `backend/mirofish_audit/test_ui/*`, `scripts/start_test_app.sh` | Local testing UI and launcher |
| `SOLANA_AUDIT.md`, `SOLANA_AUDIT_CHANGES.md` | Usage documentation and complete change inventory |
| `backend/mirofish_audit/merkle.py`, `reasoning.py`, `annotator.py` | Merkle anchoring, exposed-reasoning capture, observer-model annotations |
| `backend/mirofish_audit/dashboard.py`, `flask_api.py`, `scripts/seed_audit_demo.py` | Chain dashboard API and demo data |
| `frontend/src/views/ChainView.vue`, `frontend/src/components/chain/*`, `frontend/src/api/audit.js` | Chain dashboard UI |
| `backend/tests/test_audit_merkle_annotations.py` | Merkle, reasoning, annotation and verify-record tests |
| `backend/app/utils/graphiti_zep.py`, `backend/tests/test_graphiti_backend.py` | Local Graphiti graph backend and its tests |
| `backend/app/utils/active_hours.py`, `backend/scripts/active_hours.py`, `backend/tests/test_active_hours.py` | Active-hours normalization for generated configs |
| `backend/tests/test_audit_inputs_generation.py` | Question and assumption extraction checks |
| `backend/scripts/agent_memory.py`, `backend/tests/test_agent_memory.py` | Agent chat-history window |
| `frontend/src/composables/auditTrail.js`, `frontend/src/components/chain/{RunBar,Inspector,FullChain,BlockTree,StanceBars,StanceMeter}.vue`, `frontend/src/components/ProjectSimulations.vue` | Run switcher, shared focus and docked inspector inside the MiroFish screens |
| `backend/tests/test_run_archive.py` | Run archiving and listing |
| `frontend/src/components/chain/TxDetail.vue`, `frontend/src/views/TransactionView.vue`, `backend/tests/test_audit_transaction_view.py` | Local transaction view (replaces Explorer links for a local validator) and its tests |
| `frontend/src/components/chain/ChainLink.vue`, `ChainStrip.vue` | Chain link and live block strip inside the MiroFish views |

## Design boundary

The trail records explicit high-level decision summaries and observed outcomes.
It does not extract hidden model reasoning. Reasoning text that a provider
deliberately exposes is kept locally and only its hash is recorded. The only
sentiment-like output is the optional observer-model stance tag (section 10),
stored as a separate annotation event. The frontend adds a small testing and
inspection suite and the `/chain` dashboard. Application-generated files stay in this
checkout. The separately requested reusable Codex skills use the user's global
skills directory as an explicit exception; they are not app runtime dependencies.

## Validation

These are observed results; pending work is not described as successful.

- Merge of the Merkle/annotation/dashboard/English branch (Windows, simulated RPC):
  **143 passed, 4 skipped, 3 failed** across the audit, local Solana, model
  configuration and testing-app suites. The 3 failures assert POSIX file
  permissions (`chmod 0o600`) and fail identically on the unmerged branch on
  Windows. All backend sources compile, the dashboard API checks pass and the
  frontend builds.
- Final standard suite: **314 passed, 4 skipped**. Browser layout checks at
  320, 768, 1024, and 1440 CSS pixels found no document overflow; the viewport was
  reset and the two-pane layout was inspected at the user's actual browser size.
- Real local Q4 run: the orchestrator generated one arithmetic specialist and
  one step, then synthesized `4`. Exactly three model calls produced nine
  finalized records in nine self-hosted Solana transactions. All three decision
  records were independently reconstructed and verified through the app API.
- Later inspection found the test-validator's default cleanup had removed older
  blocks, so those development runs can report unavailable on-chain history.
  Their complete local records remain readable; retention setup is corrected
  separately rather than claiming that pruned blocks can be recovered.
- The complete 1,117,320,736-byte quantized model matches its pinned SHA-256.
  Local native JSON generation, health, discovery, and browser-origin checks
  passed. No hosted-model credentials were used for this successful run.
- Managed local-model setup and app integration: **290 passed, 4 skipped**.
  Ten focused startup tests cover reuse, missing assets, checksum failures,
  foreign services, cancellation, and offline process arguments.
- Orchestration changes: **280 passed, 4 skipped**. An in-memory mutation removing
  the model-only/manual-member guard caused three regression cases to fail.
- Live Gemini model discovery authenticated successfully. Generation attempts
  exposed a model-name compatibility issue and then HTTP 402 for depleted
  provider credits; a complete hosted-model run is not claimed. Failed requests
  retained finalized capture-error records on the self-hosted validator.
- Complete standard suite after the testing-app addition: **235 passed, 4 skipped**.
  The skipped native cases have separate self-hosted validation below.
- Generic browser demo: three members over three steps produced nine decisions
  and 23 finalized records in 14 transactions on the local validator. Member
  details, decision stepping, graph selection by click and keyboard, and independent
  Solana verification passed browser checks. No AI requests were made;
  hosted-model execution needs the user's key.
- Core audit validation before the testing-app addition passed **189 tests**
  across `backend/tests` and `tests`; the four opt-in native cases
  were skipped in that run and are checked separately against local Solana.
- Generic test engine: 21 focused tests passed, including arbitrary JSON outputs,
  original/member context preservation, prior-output links, unrestricted member
  and step counts, model-call counts, validation failures, and interruption.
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
  only. GitHub pushes were initially paused with external service calls, then
  resumed after the user's explicit authorization. Implementation changes are
  pushed to `feat/solana-decision-audit`; private settings and weights are ignored.
