# AGENTS.md: School of Thought on MiroFish

The product was called GitOfThought until 25 Oct 2026; the UI now says **School of Thought**.
Internal names stay: the `mirofish_audit` package, the `GOT1` memo prefix, graph ids.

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
landing   ─▶ questions about the prompt ─▶ deep research (search, read, quote-checked facts)
          ─▶ brief.md with 8-12 roles (or upload your own brief)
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
| Landing: prompt, questions, research, brief | `frontend/src/views/Home.vue` (the `/1` design: heading, prompt box with the attach indicator and model switch, history; files attached make the prompt the simulation question and skip to the project build), `backend/app/services/research_agent.py`, API `app/api/research.py` (`/api/research/{grill,start,<task>}`) |
| Landing parts and variations `/1` to `/5` | `components/landing/{LandingNav,ModelSwitch,Attachments,FishStream}.vue`; `views/landing/Landing{1..5}.vue` with `composables/landingCompose.js` (Continue asks the questions and hands over to `/` at the questions stage) |
| Model profiles (NVIDIA / Better models) | `app/utils/model_profiles.py`, `app/utils/responses_client.py`, API `app/api/settings.py` (`/api/settings/models`), routing in `app/api/llm_gateway.py` |
| Brand | `frontend/src/components/BrandMark.vue` (GitOfThought mark in every header) |
| History (briefs, projects, simulations) | `backend/app/api/history.py` (`/api/history`), saved research jobs in `uploads/research/`, `frontend/src/components/HistoryDatabase.vue` |
| Resizable split on step pages | `frontend/src/composables/splitPane.js` (+ `.split-handle` styles in `App.vue`) |
| Icons | `@phosphor-icons/vue` only; no unicode glyphs or emoji as icons |
| Chain state colours | finalized green `#2F7D4F`, sent amber `#B7791F`, failed red `#B42318`, not on chain grey; shown as colour (left border or dot), not ticks or text tags |
| Demo (scripted "Is 4 a good private key?" run) | `frontend/src/views/DemoView.vue`, `src/demo/keyDemo.js` (script), `src/demo/chainMath.js` (browser SHA-256 Merkle rules matching `merkle.py`, secp256k1); chapters snap on scroll and Enter moves to the next one; chapter 08 adds the GitOfThoughts numbers (arXiv 2606.14470) and the run problems we fixed; same fish stream as the landing |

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
- One compact row in the panel header: `SR | S | A` (Strongest, Strong, All; default S: agents that reacted
  to each other more than once, facts with 2+ sources), a Labels switch for edge labels, and the counts
  ("17/44 links · 19/84 facts"). No raw-weight slider, no legend box, no title, no processing toast.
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
- There is no standalone chain page any more (`/chain` was removed); the sidebar is the chain view.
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
   - **Gemini first (current setup):** `gemini:gemini-3.1-flash-lite` for every part
     (`GEMINI_API_KEY`), thinking off with `reasoning_effort: "none"`. If it fails, the call goes to
     `GEMINI_FALLBACK_MODEL` (NVIDIA), then OpenRouter, then local. The landing switch picks
     Gemini or Better models.
   - **NVIDIA (fallback):** `nim:<model>` names go to NVIDIA's API
     (`NVIDIA_API_KEY`); primary `nim:nvidia/nemotron-3.5-super-vl-120b-a12b`, then
     `NVIDIA_FALLBACKS`, then OpenRouter (`OPENROUTER_MODEL`) and local. Thinking is
     turned off per provider. Details in SOLANA_AUDIT_CHANGES section 20.
   - **OpenRouter free models (second choice):** every model call goes through
     the backend's gateway at `/llm/v1` (`app/api/llm_gateway.py`):
     - `LLM_BASE_URL=http://127.0.0.1:5001/llm/v1`, and model names ending in
       `:free` (`LLM_MODEL_NAME`, `GRAPHITI_LLM_MODEL`, `ANNOTATOR_MODEL_NAME`).
     - `OPENROUTER_API_KEY` (organizer key) is used only for `:free` models;
       anything else goes to the local server (`LOCAL_LLM_BASE_URL`,
       `LOCAL_LLM_MODEL`).
     - **Busy models:** free pools are shared and often busy, so the gateway
       rotates through `OPENROUTER_FREE_FALLBACKS`. It turns reasoning off unless
       `OPENROUTER_REASONING=on`, because hidden reasoning eats `max_tokens`.
     - **Quota:** the key gets 50 free requests a day. After that the gateway
       uses the local model until 00:00 UTC (`OPENROUTER_LOCAL_FALLBACK=false`
       returns 429 instead). A full run makes hundreds of calls, so most of a run
       still lands on the local model.
     - **Embeddings** stay on Ollama (`GRAPHITI_EMBEDDING_BASE_URL`).
     - `GET /llm/status` shows the quota, spend and routing.
   - **Model profiles:** the switch in the landing prompt box picks NVIDIA (each part
     keeps its `nim:` model) or Better models (GPT-5.6 Luna on the Responses endpoint
     in `BETTER_BASE_URL` / `BETTER_API_KEY` / `BETTER_MODEL`, with reasoning effort by
     role: orchestrator high, reports and summaries medium, agents, annotator and
     graph low). Stored in `uploads/settings.json`, so simulations use it too.
     Callers name their role with `LLMClient(role=...)` (`X-GoT-Role` header). If Luna
     fails, the call falls back to the caller's NVIDIA model.
   - **Token use:** the gateway logs exact tokens per call to `backend/logs/llm_usage.jsonl`;
     `GET /llm/usage?since=&until=` totals them, and each run in the run list (and
     the run bar) shows its own total.
5. **Backend:** `cd backend && .venv/Scripts/python run.py` (port 5001). **Frontend:**
   `cd frontend && npm run dev` (port 3000).
6. In the browser, go Home → describe the decision → answer the questions → research →
   Build the simulation (or open "Upload it instead" for the demo seed) → Step 1 → Step 2 → Start.
   Use custom rounds (10) for a demo; about 1-2 minutes per round.

## Conventions

- **No unnecessary text in the UI.** If the user can go about their task without a piece of text,
  remove it: no taglines, captions, helper sentences or endpoint names. Labels are short; state is
  shown by colour or an icon before words.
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

- **DuckDuckGo answers repeated searches with a bot check** (HTTP 202, an "anomaly"
  page). Don't work around it: the research agent pauses DuckDuckGo for 10 minutes
  and uses the hosted web search (if configured), then Wikipedia.
- **The brief writer sometimes drops the roles list, or writes citations as "S3".**
  `clean_brief` accepts wrapped objects, role aliases and label-style citations,
  and the run asks once more when roles are missing. Numbers are kept only when a
  verified quote holds them; the rest are listed as removed.
- **The Responses endpoint needs "json" in the input for JSON mode.** System prompts go
  to `instructions`, which doesn't count. `responses_client.chat_to_responses` adds a
  developer note. Before that, every JSON call failed and Luna was benched, so
  "Better models" ran mostly on NVIDIA without saying so. Check `/llm/status` `by_model`.
- **Annotator stance needs explicit guidance on leanings.** With "0 if neutral or unrelated",
  GPT models scored almost every hedged decision 0.0. Keep the "use the whole range" wording
  in `mirofish_audit/annotator.py`.
- **Generated time plans can mean 168 rounds.** Runs are capped at `SIMULATION_MAX_ROUNDS`
  (default 25) in `SimulationRunner.start_simulation`; Step 2's slider goes to 25.
- **Rounds are hours; a capped run slept through most of them.** The runner skips hours
  when no agent is active and always lets one awake agent act. Don't reintroduce empty rounds.
- **Seed posts were logged twice.** After seeding, move `last_rowid` past the seed rows, or the
  first active round logs them again (the audit never had duplicates).
- **Agents repeat themselves and like their own posts unless stopped.** `Runtime.policy_reason`
  refuses repeats and self-engagement; refusals are on chain as failed outcomes. Every turn
  gets a state card (`Runtime.state_card`) with the agent's record and what changed. Scheduled
  events come from the config generator (`scheduled_events`, `after_fraction`).
- **Agents converge unless anchored.** Each agent config carries `stance_score`, `wants`,
  `red_lines`, `would_change_if`; the state card repeats them every turn and flags drift.
  Keep the "positions must differ" instruction in the config generator.
- **The report endpoint used to wait for a terminal run status**, which never comes while the
  process is kept alive for interviews. It now needs only every world's last round.
- **Research prompts carry today's date.** Without it, models plan timelines in their
  training year.
- **Graph build progress callbacks take a third argument.** `_wait_for_batch` passes
  `{"current": ...}` (the chunk being read, for Step 1's live line) when the local Graphiti
  batch reports one. Every callback handed to `graph_builder` must accept
  `(msg, ratio, detail=None)`; a two-argument callback fails the build with a TypeError.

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
- **The graph laid out at zero width** when its pane had no size yet (report page in
  workbench mode, inspector opened before the data). `GraphPanel.vue` measures first, keeps
  the render pending until the pane has a size, and refits through a `ResizeObserver`.
  Don't go back to reading `clientWidth` once at init.
- **Clicking the graph background clears the focus** (`setFocus` with nulls and
  `open: false`); a pan is not a click (`clickDistance(4)`, `event.defaultPrevented`).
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
- **A crash can zero `run_state.json`.** Rebuild it from `twitter/` and
  `reddit/actions.jsonl` (they end with `simulation_end` when a world finished),
  then close the audit run with `mirofish_audit.cli recover`.
- **Start services so they outlive the session:** use `Start-Process` with logs in
  `.local/logs/`. For WSL, pass `-e bash -lc "<whole command>"` as one quoted
  argument.
- **Solana Explorer can't open local transactions.** explorer.solana.com is a
  public site, and browsers block it from calling `http://127.0.0.1:8899`. So
  `explorer_url` returns `None` for local or private RPCs, and every transaction
  link opens MiroFish's own view. Don't add Explorer links back for localhost.
