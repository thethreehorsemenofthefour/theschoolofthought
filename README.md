# School of Thought

Rehearse a decision before you make it.

Describe a decision. School of Thought asks what it needs to know, researches it with
cited sources, writes a brief, casts the people who would react, and simulates them for
days in two worlds. Every agent decision is recorded with the agent's stated reasons,
tagged by an observer model, closed into a Merkle block per round and anchored on Solana.
The report says where the cast started, how it moved, who held, and what would change the
outcome, and you can verify any record against the chain afterwards.

## How a run works

1. **Prompt.** One or two sentences on the landing page, or attach a brief (PDF, Markdown, text).
2. **Questions.** A few questions about the decision, so the research answers the right one.
3. **Research.** Searches, reads the best sources and keeps only facts whose quote is on the page.
4. **Brief and cast.** A brief with the options, assumptions and 8 to 12 roles: competitors,
   customers, regulators, critics.
5. **Graph.** The brief becomes a knowledge graph (Graphiti on Neo4j, or Zep Cloud).
6. **Personas.** Each role gets a profile, a position, red lines and the one thing that would
   change its mind.
7. **Simulation.** The cast acts over simulated hours in Info Plaza and Topic Community.
   Scheduled events land mid-run. Repeats and self-engagement are refused, and the refusal
   is on chain too.
8. **On the record.** Each round's decisions close into one Merkle block whose root is
   written to Solana in a memo transaction.
9. **Report.** Verdict, how the decision moved, who held and who moved, the arguments that
   carried, what would change the outcome, and the limits. Every number comes from the
   records; quotes are verbatim with record ids.
10. **Afterwards.** Chat with the report agent or any agent (interviews are audited), open
    any block or record, and verify it against the finalized transaction.

The demo page (`/demo`) walks through one full run: "Is 4 a good private key?"

## Running it

Requirements: Python 3.11 or 3.12, Node 18+, Docker (Neo4j), a Solana CLI for the local
validator, and at least one model key.

```bash
# backend (port 5001)
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # or: uv sync
cp ../.env.example ../.env                      # fill in the keys you have
.venv/Scripts/python run.py
```

```bash
# frontend (port 3000)
cd frontend
npm install
npm run dev
```

Services the backend expects (see `AGENTS.md` for the exact commands):

- **Neo4j** for the local graph backend (`GRAPH_BACKEND=graphiti`), or a Zep Cloud key.
- **Solana** local validator on `127.0.0.1:8899` with history kept
  (`scripts/start_local_solana.sh`); records are verified against it.
- **Models.** Every model call goes through the backend gateway (`/llm/v1`). The switch on
  the landing page picks a profile; each profile maps the roles (orchestrator, agents,
  annotator, graph, summaries) to a provider: Gemini, NVIDIA, OpenRouter free models, an
  OpenAI Responses endpoint, or a local Ollama model as the last fallback. Keys live in
  `.env` and are never committed.

Then open http://localhost:3000, describe a decision, and follow the steps.

## Checking the chain

- The run page shows the blocks as they close. The inspector on the right opens any block,
  record or transaction.
- **Verify** recomputes the record hash, walks the Merkle proof and reads the root from the
  finalized memo transaction on the validator.
- `POST /api/audit/<simulation>/verify` does the same from the command line.

## Reasoning check

`experiments/cot_vs_interp/` asks how far an agent's stated reasoning can be trusted: it
slips a hint into prompts and compares what changed with what the chain of thought admits,
and with a linear probe on the model's activations. The newest run's numbers appear on the
demo page and at `/reasoning/<simulation>`.

## Repository

| Path | What |
| --- | --- |
| `backend/app/` | Flask API: research, graph, simulation, report, settings, model gateway |
| `backend/mirofish_audit/` | Audit core: capture, records, store, Merkle, annotator, Solana, dashboard API |
| `backend/scripts/` | Simulation runners (subprocesses) and the local validator script |
| `frontend/src/` | Vue 3 app: landing, step pages, chain inspector, graph, demo |
| `experiments/cot_vs_interp/` | Reasoning check (own venv with GPU PyTorch) |
| `AGENTS.md` | Architecture, conventions, local setup and the pitfalls we hit |
| `SOLANA_AUDIT.md`, `SOLANA_AUDIT_CHANGES.md` | Audit design and the change log |

## Tests

```bash
cd backend && .venv/Scripts/python -m pytest -q    # three POSIX chmod tests fail on Windows
cd frontend && npx vite build
```

## Licence

AGPL-3.0, see `LICENSE`. The simulation engine this project builds on is open source
under the same licence.
