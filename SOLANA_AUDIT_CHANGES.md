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

## 19. OpenRouter free models through one gateway

Model calls now go to OpenRouter's free models (an organizer key) instead of Ollama.
All callers speak the OpenAI API: the report agent, the config and profile generators,
the OASIS agents through camel, the annotator and Graphiti. So they point
`LLM_BASE_URL` at a gateway in the backend (`/llm/v1`, `app/api/llm_gateway.py`)
rather than each learning about OpenRouter.

- **Free only:** a model reaches OpenRouter only if its name ends in `:free`;
  fallbacks without it are skipped, and anything else goes to the local server.
  Spend stays at $0.
- **Rotation:** free pools are shared and often rate-limited upstream, so a busy
  model is rested for 60 s and the next one in `OPENROUTER_FREE_FALLBACKS` is
  tried. A model that cannot turn off reasoning is skipped for the day.
- **Reasoning off by default:** reasoning models spent a 300-token budget on
  hidden reasoning and returned nothing. With `reasoning: {"enabled": false}` the
  same call returns clean JSON in about 30 tokens.
- **Quota:** the key allows 50 free-model requests a day (read from `/key`).
  Once they are used, the gateway falls back to `LOCAL_LLM_MODEL` until 00:00 UTC,
  or returns 429 if `OPENROUTER_LOCAL_FALLBACK=false`. It also stays under about
  18 requests a minute.
- **Checked live:** JSON (report and config generators), tool calls (agents) and
  the annotator's JSON schema all work through the gateway. The free model's
  stance tags are much more sensible than `llama3.2:1b`'s.
- `GET /llm/status` reports the quota, spend, routing counts and the last
  upstream error. Embeddings stay on Ollama.

## 20. NVIDIA's API first, OpenRouter free models second

OpenRouter's 50 free requests a day cannot carry a run. The gateway now also routes
`nim:<model>` names to NVIDIA's API (`NVIDIA_API_KEY`, build.nvidia.com):

- **Order:** NVIDIA (`LLM_MODEL_NAME`, then `NVIDIA_FALLBACKS`) → OpenRouter free
  (`OPENROUTER_MODEL`, then `OPENROUTER_FREE_FALLBACKS`) → local. Only `nim:` names
  reach NVIDIA and only `:free` names reach OpenRouter.
- **Models, tested with this key:**
  - `nemotron-3.5-super-vl-120b-a12b` (primary): JSON in 0.5 s, tool calls in 1.4 s,
    strict JSON schemas work.
  - `nemotron-3.5-lightning-30b-a3b`: JSON in 0.3 s.
  - `deepseek-v4.1-flash`: sent no bytes in 4 minutes when tried, so it is last.
  - `meta/llama-3.3-70b-instruct` is retired (410); `kimi-k2.6` and
    `nemotron-3-super-120b` are not provisioned for the key (404).
- **Thinking off:** NVIDIA's reasoning models also spent a 300-token budget on hidden
  reasoning. The gateway sends `chat_template_kwargs: {"thinking": false}` (OpenRouter
  gets `reasoning: {"enabled": false}`), each only to its own provider.
- **Failures:** a model that stalls (timeout) is rested for 5 minutes, a rate-limited
  one for 1 minute, and a retired or unprovisioned one for the day. The gateway stays
  under about 35 NVIDIA requests a minute.
- **Checked live through the gateway:** the report and config JSON, agent tool calls,
  the annotator and Graphiti-style strict schemas are all served by NVIDIA; the
  OpenRouter quota stays in reserve.

## 21. Exact token use per run, and recovering from a crash

**Token logging.** Every answered model call through the gateway appends a line to
`backend/logs/llm_usage.jsonl` (`app/utils/llm_usage.py`): provider, model, the
token counts the provider returned, and which part of MiroFish made the call,
read from the request:
- `agents`: it sends tools
- `annotator`: it asks for the `annotations` schema
- `knowledge_graph`: Graphiti's "Respond with a JSON object" prompts
- `structured`: report and config JSON
- `text`: anything else

`GET /llm/usage?since=&until=` adds the counts up over a window, and
`/llm/status` shows the totals since the gateway started.

Each run in `/api/simulation/<sim>/runs` gets `tokens` (calls, in/out, by caller)
for its window: its start to the next run's start, closed 30 minutes after it
completes. The run bar shows the total, with the breakdown on hover. Runs that
started before logging existed get no total rather than a partial one, using the
`logging_started` marker the gateway writes when it starts. Streamed responses
aren't counted; MiroFish's callers don't stream.

**Before logging, an estimate** for one 10-round run: about 500–700 calls and
1.5–2.5M tokens, almost all input.
- **Agent turns:** about 6–8k tokens each. That's the system prompt (~350), the
  tool list (710–1,600), the posts the agent reads (~84 tokens each) and its
  last few turns.
- **Graph updates:** each batch of 5 actions sets off a Graphiti update of
  several calls.

**Crash recovery (25 Oct 02:23).**
- **What survived:** the machine went down while the 01:31 run's environment
  waited for interviews. Both worlds had finished all 10 rounds at 01:48.
- **The state file:** `run_state.json` was left as 47,611 zero bytes. It was
  rebuilt from the action logs (`simulation_end` markers, counts, simulated
  hours); the zeroed file is kept as `run_state.json.zeroed-by-crash`.
- **The audit run:** closed with `mirofish_audit.cli recover`; 343 records, all
  finalized.
- **Restarting the services:** they now run as independent processes, logging to
  `.local/logs/`, so they survive the chat session that started them. When
  `Start-Process` launches WSL, the bash command must be one quoted argument;
  otherwise bash runs only its first word, and the validator never started.

## 22. Landing page: questions, deep research, brief; model profiles

**The new start.** The landing page (`frontend/src/views/Home.vue`) no longer asks
for an uploaded document. You describe the decision in a sentence or two:
1. **Questions** (`POST /api/research/grill`): 4–6 questions specific to the
   prompt (who decides, the real options, the horizon, how success is measured,
   the worry, numbers only you know), each with suggested answers. You can skip them.
2. **Research** (`POST /api/research/start`, polled at `GET /api/research/<task>`).
   `app/services/research_agent.py` does the following:
   - plans 8–10 searches and finds pages
   - reads up to 12 of them, at most two per site
   - extracts facts with exact quotes, keeping a fact only if its quote appears in the page
   The page shows the plan, each search, each source's status and the fact count live.
3. **Brief.** The writer returns structured JSON and the markdown is rendered in
   code, with these sections: decision and options, cited background, key
   numbers, 8–12 roles, assumptions A1…, the opening event and sources [S#].
   - A number is kept only if its digits appear in a verified quote from the
     source it cites; the page reports how many were removed.
   - The review has tabs for Overview, Roles, Evidence (numbers, background,
     sources with their quotes) and Markdown (editable).
   - "Build the simulation" hands `brief.md` and the requirement to Step 1, as an
     upload did before. Uploading your own files is still there.

Dates: the prompts include today's date, so timelines are not anchored to the
model's training year. The landing state survives a reload (session storage).

**Search.** The search order depends on the profile:
- Better profile: the model's hosted web search first, then DuckDuckGo Lite.
- NVIDIA profile: DuckDuckGo Lite first, then the hosted search if one is
  configured.
- Wikipedia is the last resort in both.

When DuckDuckGo answers with a bot check (HTTP 202, "anomaly"), it is left alone
for 10 minutes rather than retried. Whatever finds a page, the page is fetched
here, with a reader fallback for JavaScript pages, and every quote is checked
against its text.

**Model profiles** (`app/utils/model_profiles.py`, `GET/POST /api/settings/models`,
the switch in the prompt box). The choice is stored in `uploads/settings.json`,
so it reaches the simulation subprocesses too.
- **NVIDIA:** each component keeps the `nim:` model its own setting names (what
  every run so far used), with thinking off.
- **Better models:** GPT-5.6 Luna on a Responses-API endpoint (`BETTER_BASE_URL`,
  `BETTER_API_KEY`, `BETTER_MODEL`). Reasoning effort is set by role:
  - orchestrator (research plan, brief, report agent): high
  - reports and config JSON, and per-source summaries: medium
  - agents' turns, the per-decision annotator and graph updates: low
- **How a call finds its role:** callers send an `X-GoT-Role` header (`LLMClient(role=...)`),
  otherwise the role is read from the request as for token logging.
- **The client:** `app/utils/responses_client.py` translates chat requests
  (system prompt, tools and tool results, JSON formats) to the Responses shape and
  back, and assembles the stream. The endpoint only streams, and its final event
  can arrive with an empty output.
- **Fallback:** if Luna does not answer, that model rests and the call goes to
  the NVIDIA model the caller asked for.

**Where the persona lives** (asked during this change): in each agent's system
prompt, about 350 tokens. Every agent call resends it with the tool list and the
last `AGENT_MEMORY_WINDOW` turns, which is why agent calls are 6–8k tokens. The
better endpoint reports cached input tokens, so the repeated prefix is cheaper
there.

**Rebrand.** Every page header shows the GitOfThought mark (`components/BrandMark.vue`).
The tab title, favicon, locale strings and the chain link no longer say MiroFish
or use an emoji. Internal names (the `mirofish_audit` package, graph ids) are unchanged.

**Frontend API base.** Calls go to the same origin by default, through Vite's
`/api` proxy, instead of `http://localhost:5001`. A tunnelled dev server (the
`allowedHosts` entry in `vite.config.js`) therefore works from another machine.
`VITE_API_BASE_URL` still overrides it.

**The cast.** The brief now casts roles the way the hand-written seed did: the
people who would talk about the decision in public and react to each other.
- **The mix:** 2–3 people inside the decision-maker's team with different
  incentives, competitors' operators, at least one group of customers or traders,
  infrastructure people, one regulator, an analyst and commentators.
- **Institutions:** at most three roles may be institutions with no person behind them.
- **Entity types:** each role carries a specific `type` (for example "Arbitrageur"
  or "Routing analyst"), shown on the role cards and written into "Who is involved"
  for Step 1's ontology.
- **Result:** for the prop-AMM prompt, the earlier cast was mostly regulators and
  issuers. It is now the desk's CIO, quant and risk officer, the rival prop-AMM
  operators, Jupiter's routing team, a Coinbase rep, RPC operators, auditors, a
  regulator, an analyst and commentators.

**Luna and JSON mode.** The Responses endpoint rejects `json_object` output unless
the word "json" is in the input messages. Our callers say it in the system prompt,
which becomes `instructions`. Until this was fixed, every JSON call failed, and
the failure benched Luna for two minutes, so most "Better models" calls quietly
fell back to NVIDIA. Two changes:
- The client adds a one-line developer note when needed.
- A rejected request (`invalid_request_error`, reported as 400) no longer benches the model.

After the fix, a full Better-profile run made 13 of 13 calls on Luna (3 on high
effort, 10 on medium) and produced 12 roles, 7 sourced numbers and 47 verified facts.

**Demo page** (`/demo`, the DEMO link in the landing navbar; `views/DemoView.vue`,
`demo/keyDemo.js`, `demo/chainMath.js`). This is a scripted run of "Is 4 a good
private key?", told as a scroll-through story:
- **The flow:** prompt, questions, research, cast, three simulated rounds, the
  chain, then the verdict. A simulated eMudhra says yes; everyone else says no.
- **Live in the browser:**
  - **Key search:** finds key 4 on the fourth guess, using real secp256k1 maths
    (k·G for k = 1, 2, 3…).
  - **Merkle blocks:** each round's block is built with the same rules as
    `mirofish_audit/merkle.py`. The roots match the Python implementation.
- **Try it:** you can verify any record's proof path against the anchored root,
  or edit a record and watch verification fail.
- **What is scripted:** the agents, the sources and the transaction signatures.
  The page says so.

## 23. Stance under GPT, 25-round cap, history from the start, run page cleanup

**Stance 0.0 under GPT.** In the first GPT-5.6 Luna run, 88 of 92 annotations had
stance exactly 0.0. The annotator worked: main points and assumptions were fine.
The stance instruction ended "0 if neutral or unrelated", and on low effort Luna
used that for every hedged decision. The question had several options, which
made it worse.
- **The new instruction:** it defines for and against relative to the proposal as
  stated, asks for the whole range (mild 0.2–0.4, clear 0.5–0.8), counts
  reservations and calls for more evidence as a slight lean against, and allows
  exactly 0 only for decisions that don't bear on the question.
- **Tested on 10 real decisions from that run:** they went from all 0.0 to −0.1
  to −0.4, matching their content. Made-up decisions that were strongly for,
  mildly for and unrelated scored 0.9, 0.6 and 0.0.

**At most 25 rounds.** Generated time plans can ask for 168 hours at 60 minutes
per round, and with no custom count the runner ran all 168.
- **The cap:** `SimulationRunner.start_simulation` now caps every run at
  `max_rounds_limit()` (`SIMULATION_MAX_ROUNDS`, default 25) and always passes
  `--max-rounds`.
- **Step 2:** shows the capped number, and its slider runs 5–25 (10 recommended).
- **Why truncating is safe:** nothing in the run loop is scheduled by hour; initial
  posts go out in round 0.

**History from the start** (`GET /api/history`, `app/api/history.py`; the rebuilt
`components/HistoryDatabase.vue`). One list, newest first, holding:
- **Research briefs:** each job is saved to `uploads/research/<id>.json` when it
  starts, with progress and the finished result. A brief stays listed until it is
  launched (`POST /api/research/<id>/launched`). Opening it goes to `/?brief=<id>`.
  A job whose server restarted mid-run shows as interrupted. A finished brief
  reopens after a restart, because `GET /api/research/<id>` falls back to the saved file.
- **Projects without a simulation yet:** graph building, graph ready or failed.
  Titles come from the brief's first heading when the project was never named.
- **Simulations:** as before.

Cards show the stage with a Phosphor icon and link to each step. The list refreshes
every 8 seconds.

**Run page and step pages.**
- **One status line:** the two per-world status cards (Info Plaza, Topic Community)
  became one line: round, simulated time and actions. Both worlds always run
  together, so the per-world counts in the feed header went too.
- **The feed is a chat:** oldest first, the side changes when the speaker changes,
  bubbles overlap slightly, and it follows new messages while you are at the bottom.
- **No separate log panels:** the "Simulation monitor" (Step 3), the "System dashboard" (Steps 1 and 2) and
  the "Console output" (Step 4) are gone; Step 4 no longer polls the console log.
- **Step 2:** the per-world recommendation cards are gone too; both worlds always run.
- **Resizable split:** the graph and workbench divider can be dragged on every step
  page (`composables/splitPane.js`). It is remembered in the browser; arrow keys
  nudge it and a double-click resets it.
- **No language dropdown:** removed from the headers (English only).
- **Landing page:** the text describing the models and the rail's Models block are
  gone; only the switch remains.

**Icons.** Unicode symbols used as icons (arrows, ◆ ◇ ◈, ⛓, ✓ ✕, ▶, ●, ↻, ⚠ and
emoji) are replaced by `@phosphor-icons/vue`. Typographic characters that are
content are kept: the multiplication sign in numbers, superscripts, "‖" in hash
notation, dashes and quotes.

## 24. School of Thought, Gemini, and a quieter UI

**Name.** The product is now **School of Thought** in the UI: wordmark, tab title,
landing and demo copy, locale strings and the transaction view. Internal names stay
(`mirofish_audit`, the `GOT1` memo prefix, graph ids).

**Gemini instead of NVIDIA** (`gemini:<model>` in the gateway).
- **The default profile is now "Gemini":** `.env` points `LLM_MODEL_NAME`,
  `GRAPHITI_LLM_MODEL` and `ANNOTATOR_MODEL_NAME` at `gemini:gemini-3.1-flash-lite`.
  Calls go to Google's OpenAI-compatible endpoint with `GEMINI_API_KEY`, and
  `reasoning_effort: "none"` keeps thinking off.
- **Tested on that endpoint:** plain text, JSON object, JSON schema (the annotator)
  and two-turn tool calls without echoing Gemini's thought signatures. Each answered
  in about 0.5–0.8 s.
- **Fallback:** if Gemini fails, the call goes to `GEMINI_FALLBACK_MODEL` (NVIDIA
  Nemotron by default), then OpenRouter, then local. Rate limits and outages rest
  the model; a rejected request (400/422) does not. `GEMINI_RPM` (default 120)
  paces calls.
- **Old settings:** a saved `"nvidia"` setting reads as `"gemini"`.

**Run bar** (`RunBar.vue`).
- **Runs:** numbered in start order ("Run 3 · 25 Oct, 04:23") with a short line
  underneath (round, actions, tokens). Status is a coloured dot with the word in a
  tooltip, and there are no tags.
- **Blocks:** small tiles whose left edge shows chain state (finalized green, sent
  amber, pending dashed grey). The stance ticker is gone.
- **Moved:** the finalized count moved to the sidebar; the bar keeps an icon-only
  chain button. The Reasoning check link moved to the demo.
- **Layout:** everything sits on one 52px line.

**Sidebar** (`Inspector.vue`, `TxDetail.vue`, `FullChain.vue`, `BlockTree.vue`, ...).
- **Width:** set by dragging its left edge (360px up to 900px or 70% of the window),
  saved in the browser; the wide/narrow toggle is gone.
- **Chain state is colour, not ticks or "finalized" tags:** finalized `#2F7D4F`, sent
  `#B7791F`, failed `#B42318`, not on chain grey.
- **Checks:** the list of passing checks is gone. Only failures show, as one red notice.
- **Merkle tree:** drawn at its real width, so the selection ring is centred on the node.
- **"This run" overview:** one stat row led by the on-chain count, the question,
  stance bars with a compact key, and "Most affected" as one-line rows.

**Graph panel.**
- **Removed:** the title, the entity-type legend and the "Some content is still
  processing" toast.
- **Links:** one row: `SR | S | A`, a Labels switch, and "17/44 links · 19/84 facts".

**Report (Step 4).**
- **Right column removed:** the section steps, timings and the event log are gone.
- **Report:** a 760px column in Space Grotesk; nothing switches to serif.
- **Progress:** while writing, one line ("Writing section 3 of 6") with a thin bar.
- **Next step:** "Chat with the agents" appears when the report is done.

**Elsewhere.**
- **Headers:** the step headers show only "Step N/5"; the step name and status are gone.
- **Chat:** messages from different speakers are spaced apart instead of overlapping.
- **History:** cards drop the separate "Run" action, because "Agents" opens the run once there is one.

**Demo.**
- **Colours:** cobalt replaces orange, and the DEMO pill is neutral.
- **Intro:** "One security authority seems to believe so. Cryptographers, browsers,
  auditors and anyone with a brain say no. Let's ask the School of Thought to have
  swarmlings represent their views."
- **Chapter 01:** now "2 be or not 2 be. That is the question."
- **Removed:** the eyebrow, the scripted-demo note and two chapter captions.
- **Outline:** vertically centred.
- **Chapter 08, Reasoning check:** the headline numbers come live from the newest run
  that published one (a hint changed 32% of answers against 28% for a neutral
  sentence; none of the changed answers mentioned it; 86% were readable from
  activations before reasoning). It links to the full page.

## 25. Chain analysis under the report; no standalone chain page

**Chain analysis** (`components/ChainAnalysis.vue`, shown under a finished report). It
uses the run's decisions and the knowledge graph:
- **Propagation:** a breadth-first search over who reacted to which decision, starting
  from the five decisions with the largest reaction trees, drawn hop by hop.
- **QuickSearch:** instant search over graph nodes (name, summary, type) and facts.
- **Graph neural network:** two graph-convolution layers (symmetric-normalised, no
  trained weights) over the influence graph, applied to each agent's mean stance;
  PageRank sets node size.

**Removed:**
- **Standalone chain page:** the `/chain` route, `ChainView.vue` and the header
  `ChainLink.vue` are gone. The sidebar is the only chain view; the standalone
  transaction page opens the run page with the block or record focused.
- **Navigation:** the demo header's "New decision" and DEMO links, and the report's
  "Chat with the agents" button.
- **Endpoint text:** the endpoint and description lines on the Step 1 and Step 2 cards.

**Other changes:**
- **Research:** up to 25 searches (no fixed count asked for) and up to 20 sources read.
- **GraphRAG build:** shows the chunk being processed (number and opening words) and the
  entities the last chunk produced (local Graphiti only).
- **Step 2:** persona cards show initials, name and role only; topic chips are no longer blue.

## 26. Agents that remember, refuse repeats, and react to events

An assessment of the microreactor run found consensus amplification: actors restating
the same cautious position, no evolution between rounds, no strategic conflict, self-likes,
and misattributed facts. Changes, by cause:

**Empty rounds (17 of 25 had no decisions).** Rounds advance the clock one hour each, and
nobody was active after 21:00 or before 08:00, so a 25-round cap spent most rounds asleep.
Now the clock skips hours when no agent is active, and if the activity draw picks nobody at
an active hour one awake agent still acts (`run_parallel_simulation.py`).

**Duplicate R0/R2 posts.** A replay bug, not duplicate generation: the seed posts were
logged by hand, but the database cursor was not moved past them, so the first active round
read them again. Fixed; the audit trail had them once all along.

**Repetition and self-engagement** (`mirofish_audit/runtime.py`, `capture.py`). Before an
action runs, the audit layer checks it:
- A post, comment or quote that repeats what the same agent already said (same opening,
  shared phrases, or the same vocabulary) is refused.
- Liking, voting on or reposting your own post, or following or muting yourself, is refused.
A refusal is recorded as a decision with a failed outcome and its reason, so it is on chain,
and the agent gets the reason back as the tool result. The dashboard exposes it as
`outcome.error`.

**Persistent state** (`Runtime.state_card`). Each turn's prompt ends with the agent's record:
its latest annotated stance and main points, how often it has posted and its last post,
what others posted since its last turn, and any scheduled event, plus the rules (no restating;
act only on new information, a changed position, a commitment or an offer; otherwise
`do_nothing`; attribute statements to who made them). It is appended to a copy of the
turn's last message, so it never enters the agent's memory.

**Consequential events.** The config generator now plans 3–6 scheduled events (funding
decisions, overruns, rulings, rival bids, opposition, price moves) at fractions of the run,
each posted by the actor who would announce it. The runner posts them at the matching
round in both worlds; they are logged as that round's actions and shown to the other
agents as "New development".

**Factual grounding.** Persona generation now attributes products, projects and figures
only to the organisation the context gives them to, invents no numbers, and gives each
entity its own interests and points of disagreement.

**Measuring decision change.** The chain analysis under the report opens with "Decision
movement": mean stance per round, how many agents changed position (a move of 0.3 or
more against their previous mean), and how many actions were refused.

**Also in this round:** "Generate report" is enabled as soon as every world has run its
last round, while the process stays up for memory writes and interviews; the sidebar's
stat row wraps to two columns when the sidebar is narrow; the demo's prompt card has no
model switch.

## 27. Agents hold their positions; the report starts when the rounds are in

**Convergence.** Agents drifted to the same cautious consensus because nothing anchored
them: personas described style and background, the feed showed everyone the same popular
posts, and each turn only asked for "social media actions".
- **A position per agent** (`AgentActivityConfig`): `stance_score` (−1 to 1), `wants`,
  `red_lines` and `would_change_if`, generated with the agent configs from the decision
  question and the entity's own interests. The generator is told positions must differ,
  with some entities clearly for and some clearly against.
- **The state card holds the line** (`Runtime.state_card`): every turn repeats the position,
  and if the agent's annotated stance has drifted more than 0.4 from it, tells the agent
  to return to its position unless a development met its condition. The rules now start with
  "hold your position unless your condition is met; agreement is not a goal; before you
  agree with anyone, answer the post you most disagree with."
- **Personas know the decision:** the persona generator receives the simulation requirement
  and asks for the entity's own position, conditions and what would change its mind.

**Only words get a stance.** The annotator scored likes, reposts and follows too, and since
it never sees what they pointed at, each came out 0.0 and pulled every average to neutral.
It now scores posts, comments, quotes and interviews only (`Runtime.SCORED_ACTIONS`).

**Landing page and demo.** The second line of the heading is muted, the prompt card sits on
a deeper shadow with a faint warm wash behind the hero, example chips show an arrow on
hover, and a small swarm of fish silhouettes, each facing its own way, drifts in the
bottom-right corner of the landing and demo pages (`components/SwarmMark.vue`; hidden on
phones and still under reduced motion).

**Report gate.** `POST /api/report/generate` refused with 409 while the run was not in a
terminal status, and the process stays alive after the rounds for interviews. The report
reads the database and the audit trail, so it may start once every world has run its last
round (`SimulationRunner._check_all_platforms_completed`), even while the graph backlog
drains. Both checks in the endpoint use this rule.

## 28. The report says what the cast decided

The generic report path was a stub left from the AMM demo: it refused to recommend
("needs an economic model"), and its wording leaked that demo into every decision
("tagged for launching this quarter", "Wait a quarter", "Coinbase only").

`decision_report.SimulatedDecision` now writes the report for any question that is not the
market-making demo, from the audit trail and the agents' positions in `simulation_config.json`:
- **Verdict:** where the cast ended (agents for, against, undecided, from where they started
  and the mean's move), what the agent who decides ended on (the agent named earliest in the
  question), how many held and how many moved, the brief's options, and one line on how far
  to trust it (scored decisions, rounds, tagger, both-sides agents, refused actions).
- **How the decision moved:** a table per round (scored, for, against, mean, agents who changed
  position, the scheduled event posted that round), the largest swing and what preceded it,
  and each event with the mean before and after.
- **Who held and who moved:** movers with their biggest step and what they saw just before it
  (the event or the most-reacted post), plus their stated condition for changing; holders with
  their stated position.
- **Arguments that carried:** the most-reacted posts for, against and overall, verbatim with
  record ids; the assumptions cited and which side cited them.
- **What would change the outcome:** the conditions the agents on each side gave, and the
  assumptions each side's case rests on.
- **Limits:** one scenario, model-read stance (likes and reposts unscored), personas of real
  organisations, drift, refused actions, rejected turns.

Nothing in it is generated by a model; every number comes from the records. The AMM demo
keeps its economic model (`DecisionAnalysis`) when the brief is about market making.

## 29. The landing is one box

Five variations were built at `/1` to `/5` (`views/landing/`, shared logic in
`composables/landingCompose.js`); the first became the landing. The compose stage of
`Home.vue` is now the heading, one prompt box and history:
- The paperclip in the box is the upload indicator (click or drop PDF, Markdown, text).
  Attached files show as chips. With files, the prompt is what the simulation should
  answer and Continue goes straight to the project build; without, it asks the questions.
- `ModelSwitch.vue`: the white ink slides under the chosen profile, pulses while the
  server answers, and arrow keys move between options.
- `FishStream.vue`: plain fish drifting down an S-shaped stream on the right, in loose
  schools (seeded, SMIL motion paths), behind the content. It replaces the corner swarm
  on the landing; the demo page keeps its own.
- Gone from the landing: the lede, examples, field labels and helper lines, the keyboard
  hint, the "Upload it instead" dropdown and the "How it works" rail on the first screen.

The demo page follows: the same fish stream (the corner swarm component is deleted),
chapters snap on scroll (`scroll-snap-type: y proximity` while the page is mounted) and
Enter moves to the next chapter (Shift+Enter back). Chapter 08 now sets the measured
reasoning check beside the GitOfThoughts paper's numbers (arXiv 2606.14470: memory stores
within noise of none on new problems, gains only for near-identical problems, majority
vote the one reliable gain, contradictions surfacing as merge conflicts) and the problems
we hit in our own runs with their fixes.

Chain UI fixes from the same pass:
- The inspector's question wraps in full (the three-line clamp left a sliver of a fourth
  line) and the breadcrumb row wraps instead of clipping.
- The elbow arrow before the reach number in "Most affected" / "Affected" is gone.
- `GraphPanel.vue` never lays out at zero width: it measures the container, keeps a pending
  render until the pane has a size, and a `ResizeObserver` refits the svg, zoom extent and
  centre forces when the split handle or the inspector changes the width. Before, the
  report page's default workbench mode and an inspector opened early left a blank graph.
- Clicking the graph background (not a node, a visible link or a label; a pan does not
  count) closes the detail panel and clears the focus without opening the inspector.
- The graph zooms to fit its nodes: 200 ticks are run before the first paint, the view is
  fitted (never past 1:1), fitted again with a short animation when the forces rest, and
  on every pane refit, until the user zooms, pans or drags a node.

Fixed in the same pass: the graph build failed with "wait_progress_callback() takes 2
positional arguments but 3 were given" whenever the local Graphiti batch reported the
chunk being read. Both callbacks in `api/graph.py` now take `detail=None` and store it as
the task's `progress_detail`, which Step 1 shows as the live chunk line.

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
