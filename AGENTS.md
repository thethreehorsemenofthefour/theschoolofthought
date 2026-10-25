# AGENTS.md: GitOfThought on MiroFish

Guide for coding agents and new contributors working on this fork. Read it before
changing code. `SOLANA_AUDIT_CHANGES.md` has the detailed change log, and
`SOLANA_AUDIT.md` has the audit design.

## What this project is

MiroFish is a multi-agent social simulation. You upload a brief, it builds a
knowledge graph, generates agent personas and runs them in two simulated worlds,
**Info Plaza** and **Topic Community**. It then writes a report, and you can chat
with the agents afterwards.

This fork adds **GitOfThought**: every agent decision is recorded with the agent's
stated reasons. A small observer model tags each decision with main points, a
stance on the decision question and the assumptions it relies on. Each round
closes into one Merkle block whose root is written to **Solana** (a local
validator in development). The use case is a quant desk deciding whether to
enter a market. The demo seed is a SOL-USDC prop AMM launch
(`D:\oxhack\seeds\prop-amm-market-entry.md`, with assumptions A1-A8).

Internally the two worlds are the OASIS `twitter` and `reddit` platforms. **Never
show "Twitter" or "Reddit" in the UI.** Use Info Plaza and Topic Community
(`WORLD_NAMES` in `mirofish_audit/dashboard.py`, `worldName` in the frontend).

## How it fits together

```
seed brief ─▶ Step 1  ontology + graph (Graphiti on Neo4j, or Zep Cloud)
           ─▶ Step 2  personas, simulation config (+ audit_question, audit_assumptions)
           ─▶ Step 3  run: backend/scripts/run_parallel_simulation.py (OASIS + CAMEL agents)
                │       each tool call ─▶ mirofish_audit.capture (decision, outcome)
                │       end of round  ─▶ annotator (observer tags) ─▶ round_manifest
                │                     ─▶ Merkle batch ─▶ memo tx on Solana (GOT1:<root>:...)
                │       live graph memory: agent activity ─▶ Graphiti episodes
           ─▶ Step 4  report agent (graph search tools, agent interviews)
           ─▶ Step 5  chat with the report agent or any agent (interviews are audited)
```

- **Audit store:** a per-simulation SQLite file (`uploads/simulations/<sim>/audit/audit.sqlite3`).
  Records are content-addressed and chained per agent by `previous_id`. Exposed
  reasoning stays local, and only its hash is recorded.
- **Anchoring:** `MIROFISH_AUDIT_ANCHOR=merkle` writes one root per block (the default).
  `full` puts whole records into memos.
- **Verification:** record hash → Merkle proof → root in a finalized memo transaction.
  It runs from the UI (Verify button) or `POST /api/audit/<sim>/verify`.

## Where things live

| Area | Path |
| --- | --- |
| Flask app, MiroFish APIs | `backend/app/` (`api/simulation.py`, `services/*`) |
| Local graph backend (Zep-compatible client on Graphiti) | `backend/app/utils/graphiti_zep.py`, switch in `app/utils/zep.py` (`GRAPH_BACKEND`) |
| Simulation config generation | `backend/app/services/simulation_config_generator.py` |
| Simulation runners (subprocesses) | `backend/scripts/run_*_simulation.py`, helpers `active_hours.py`, `agent_memory.py` |
| Audit core | `backend/mirofish_audit/` (`capture`, `records`, `store`, `runtime`, `merkle`, `annotator`, `solana`, `cli`) |
| Audit read API for the UI | `mirofish_audit/dashboard.py` + `flask_api.py` → `/api/audit/<sim>/{chain,chain/full,decisions,blocks,events,graph,tx/<signature>,verify}` |
| Team's separate testing app (not the MiroFish UI) | `mirofish_audit/testing_app.py`, `test_ui/`, `local_model.py`, `local_solana.py` |
| Frontend (Vue 3 + Vite) | `frontend/src/views/*` (one per step), `components/Step*.vue`, `GraphPanel.vue` |
| Chain UI inside MiroFish | `frontend/src/composables/auditTrail.js`, `components/chain/*` |
| Step 4 report | `backend/app/services/report_agent.py`; decision questions use `services/decision_report.py` (rules, model, evidence, limits) |
| Reasoning check (CoT vs. activations) | `experiments/cot_vs_interp/` (own venv with GPU PyTorch), page `views/ReasoningCheckView.vue`, API `/api/audit/<sim>/reasoning-check` |
| Locale strings | `locales/en.json` (English only; the zh locale was removed) |

### Chain UI: one run, one focus, one inspector

Everything chain-related in the MiroFish screens hangs off shared state in
`composables/auditTrail.js`:

- **Run.** Which run is shown. `GET /api/simulation/<sim>/runs` lists three kinds:
  - the current run
  - archived runs (a restart moves the run's files to `runs/<id>/` instead of
    deleting them)
  - older audit-only runs, whose feeds were deleted before archiving existed

  Each run links to its audit run (`audit_run_id`). The selection is kept in the
  URL as `?run=<id>`.
- **Trail.** The selected run's decisions (`/decisions`) and chain with Merkle
  leaves (`/chain/full`). It's polled once per page, however many components read it.
- **Focus.** `{ agentId, batchId, eventId }`: an agent, a block (round) and/or a
  record. Every component reads and writes it:
  - the feed filters to the focused agent and round, and highlights the record
  - graph nodes of agents set the agent focus, and the focused node gets an orange ring
  - the run bar's blocks set the block focus and outline the focused agent's blocks
  - the inspector follows the focus
- **Inspector** (`Inspector.vue`, docked right; the page narrows beside it). It
  shows the most specific thing focused, with a breadcrumb to widen the focus:
  - **run overview:** question, stance by round, who leans which way,
    assumptions, `FullChain` (every block with its `BlockTree` Merkle tree)
  - **agent:** graph profile, stance by round, assumptions, its records lit up on the chain
  - **block:** Merkle tree and records
  - **record:** stated reasons, observer tags, proof, transaction, Verify
  - **transaction** (`TxDetail.vue`, focus `tx`): the anchoring transaction
    read from the validator by `GET /api/audit/<sim>/tx/<signature>`. It shows
    the decoded memo, the block it anchors and the checks. Any other focus
    change closes it. The same panel is the standalone page
    `/tx/<signature>?sim=<id>`.

**Influence** comes from explicit targets only, never inferred: the post, comment
or agent a decision acted on. `influence_of` in `dashboard.py` returns it in
`/decisions`:
- **edges:** author → reacting agent, weighted comment/quote 3, repost 2,
  like/follow/mute 1
- **reactions:** decision → the decisions that reacted to what it created, used
  for cascade trees (replies to one's own post are excluded)
- **agents:** per-agent decision counts, used for dependence = reactions ÷ the
  reacting agent's decisions

In the graph panel:
- influence arrows are black, and their **opacity** is the strength (steep
  curve: only the strongest read as solid). Don't reintroduce colour for
  strength; orange is reserved for the focused agent's ring.
- grey fact lines stay faint (more sources, slightly darker)
- "Links: Strongest / Strong / All" picks what's shown (default Strong: agents
  that reacted to each other more than once, facts with 2+ sources) and reports
  "N of M" counts. There's no raw-weight slider. Edge labels start off.
- focusing an agent keeps its links and fades the other influence links
- clicking an arrow shows its breakdown, the dependence percentage and the reactions

`InfluenceTree.vue` draws who a decision affected in three places:
- the overview ("Who was affected most": the top 3 root decisions)
- each record ("Who it affected")
- each agent, alongside its "Depended on / Influenced" lists

Components:
- `RunBar.vue` is the one bar under the header on Step 2, 3, 4 and 5. It has the
  run switcher, the block strip and the focus chips.
- `FullChain.vue`, `BlockTree.vue`, `StanceBars.vue` and `StanceMeter.vue` draw
  the chain and stance.
- `ProjectSimulations.vue` lists a project's simulations and how many runs each keeps.
- The standalone dashboard `/chain/:sim` still exists. It accepts `?event=` and `?block=`.
- Old calls of the form `openAudit(sim, { type })` still work; they set the focus.

## Running everything locally (what the demo uses)

Hardware assumption: one 8 GB GPU. Models are served by Ollama.

1. **Ollama:** start it with
   `OLLAMA_NUM_PARALLEL=2 OLLAMA_FLASH_ATTENTION=1 OLLAMA_CONTEXT_LENGTH=8192 OLLAMA_KV_CACHE_TYPE=q8_0 ollama serve`.
   - Models: `qwen2.5:7b` (agents and Graphiti), `llama3.2:1b` (annotator) and
     `nomic-embed-text` (embeddings).
   - `llama3.1:8b` skipped tool calls about half the time. qwen2.5:7b made 15/15
     valid audited calls.
2. **Neo4j for Graphiti:**
   `docker run -d --name mirofish-neo4j -p 127.0.0.1:7474:7474 -p 127.0.0.1:7687:7687 -e NEO4J_AUTH=neo4j/mirofish-local -v mirofish-neo4j-data:/data neo4j:5.26-community`
3. **Solana:** run `scripts/start_local_solana.sh` (WSL or Linux) on `127.0.0.1:8899` with
   the repo ledger `.local/solana/ledger`. It must keep its history
   (`--limit-blockstore-size` at the maximum). Otherwise blocks are purged within
   minutes and records can't be verified. The payer is `.local/solana/payer.json`.
4. **`.env`** (copy `.env.example`):
   - `LLM_BASE_URL=http://127.0.0.1:11434/v1`, `LLM_MODEL_NAME=qwen2.5:7b`
   - `GRAPH_BACKEND=graphiti`, `GRAPHITI_LLM_MODEL=qwen2.5:7b`
   - `MIROFISH_AUDIT_ENABLED=true`, `SOLANA_RPC_URL=http://127.0.0.1:8899`
   - `MIROFISH_AUDIT_STRICT=false` (small models occasionally send malformed
     arguments; the rejection is recorded and the round continues)
   - `MIROFISH_ANNOTATOR_ENABLED=true`, `ANNOTATOR_MODEL_NAME=llama3.2:1b`
   - `AGENT_MEMORY_WINDOW=6`
5. **Backend:** `cd backend && .venv/Scripts/python run.py` (port 5001). **Frontend:**
   `cd frontend && npm run dev` (port 3000).
6. In the browser, go Home → upload the seed → Step 1 → Step 2 → Start.
   Use custom rounds (10) for a demo; about 1-2 minutes per round.

## Conventions

- **English only** in code, prompts, logs, UI and docs.
- **Team code wins** on merges, except for changes the user explicitly asked for:
  Merkle anchoring, annotations, the chain UI, English, the local Graphiti and
  Ollama stack and the MiroFish UI integration. Resolve conflicts by keeping both
  where possible.
- **Never push** without the user's go-ahead. Commit only when asked.
- **Audit records are immutable** (SQLite triggers). Fix data issues with new
  records (for example `python -m mirofish_audit.cli recover <repo-relative sim dir> --run-id <id>`),
  never by editing rows.
- **Keep the design boundary:** record stated summaries and observed outcomes.
  Don't extract hidden reasoning. Exposed reasoning is hashed, not published.
- **Feature flags** default to the original behaviour when unset: `GRAPH_BACKEND`,
  `AGENT_MEMORY_WINDOW` and the annotator. Zep Cloud keeps its fixed 600 s
  ingestion deadline.

## Testing

- **Backend:** `cd backend && .venv/Scripts/python -m pytest -q`. Three tests that assert
  POSIX `chmod 0o600` fail on Windows; that's expected.
  `tests/conftest.py` resets `GRAPH_BACKEND` and `MIROFISH_AUDIT_STRICT`, so a
  local `.env` doesn't change results.
- **Frontend:** `cd frontend && npx vite build`.
- **UI checks:**
  - Check every MiroFish screen at desktop width (1440×900), not just the chain
    dashboard: Home/History, project, Step 2, run, report, chat.
  - Open the slide-over from a feed card, a graph node and the strip.

## Pitfalls we hit

- **The free-form report argued for a conclusion it picked first.** It chose
  "wait a quarter" while planning, invented quotes, and contradicted the run's
  own stance data. Decision questions now get `decision_report.py`, where:
  - the numbers are computed in code
  - inputs from the brief must be quote-checked
  - nothing is recommended from placeholder economics
  - agent approval never feeds the verdict
  - quotes are verbatim posts with record ids
- **A restart used to delete the previous run.** It now archives it to `runs/<id>/`
  (`SimulationRunner.archive_current_run`). Runs from before that change survive
  only as audit trails. The run page rebuilds their feed from the decisions.
- **Scroll anchoring dragged the inspector to the bottom** as the chain loaded
  below short content. `.body` sets `overflow-anchor: none`.
- **The run page used to force-restart on load.** `/simulation/:id/start` now shows
  the existing run. Step 2 asks for a fresh run with `?restart=1`, and Restart
  keeps the previous round count. Hot-reloading `Step3Simulation.vue` while the
  page is open used to fire restarts.
- **Opening Step 2 used to stop a live run.** It no longer does.
- **Generated configs wrote `active_hours` as `"10:00-14:00"` strings.** So no agent
  ever matched an hour and rounds were empty. Normalized in
  `app/utils/active_hours.py`, with a morning `start_hour`.
- **Agents resend their whole history every round.** Without `AGENT_MEMORY_WINDOW`,
  Ollama's context cut off the system prompt and tools, and tool calls failed.
- **Graph memory updates dominate the GPU.** Stopping a run waits for the Graphiti
  backlog, which can take minutes. The annotator has a 180 s timeout, retries a
  timed-out batch as a whole, retries skipped decisions one at a time, and
  requests a JSON schema.
- **Graphiti relation names from a local model can be garbage.** For example, a
  Chinese paragraph. Malformed names are shown as `RELATES_TO`.
- **The backend venv launcher can leave a child process holding port 5001.** Kill
  it before restarting.
- **Solana Explorer can't open local transactions.** explorer.solana.com is a
  public site, and browsers block it from calling `http://127.0.0.1:8899`. So
  `explorer_url` returns `None` for local or private RPCs, and every transaction
  link opens MiroFish's own view. Don't add Explorer links back for localhost.
