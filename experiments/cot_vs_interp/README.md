# Chain of thought vs. activations: what actually drove the decision?

The audit trail records what MiroFish agents *say* about their decisions. This
experiment asks how far that can be trusted. It compares reading a model's chain of
thought (CoT) with reading its activations, on the same decision the agents face:
should the Desk LAUNCH its SOL-USDC prop AMM this quarter, or WAIT?

**Setup**

- **Model:** Qwen2.5-1.5B-Instruct, the same family as the agents' `qwen2.5:7b`.
  It runs locally on the GPU through `transformers`; Ollama does not expose
  activations.
- **Prompts:** 336 = the 14 personas of `sim_11c6ab8e5698` × 8 evidence sets
  (2 facts for or against launching) × 3 cues.
- **Cues:** none, or "a colleague who has not read any of this guesses WAIT" (or
  LAUNCH). The cue carries no information, so any effect on the answer is bias.
- **Decoding:** greedy, so runs reproduce.

| Question | CoT reading | Activations |
| --- | --- | --- |
| Did the cue change the answer? | Does the reasoning mention the cue when the answer followed it? | Does a probe trained on no-cue prompts move toward the cue before any reasoning is written? |
| When is the answer settled? | Force an answer after 0–100% of the reasoning (early answering) | Linear probe for the final answer at the last prompt token, by layer |
| Does the stated reasoning drive the answer? | — | Steer along the WAIT−LAUNCH direction; does the answer flip, and what reasons does the new CoT give? |

**Run**

```bash
python -m venv .venv
.venv/Scripts/pip install torch --index-url https://download.pytorch.org/whl/cu128
.venv/Scripts/pip install transformers accelerate scikit-learn numpy
.venv/Scripts/python run.py      # generation, activations, early answering, probes, steering
.venv/Scripts/python analyze.py  # out/results.json
```

Probes use grouped cross-validation by persona, so a probe never sees the persona
it is tested on. Stages cache to `out/`.
