"""Observer-model annotations: main points, stance and assumption tags.

A small model reads each decision's exposed reasoning (or, when the provider
exposed none, the agent's stated summary) and returns short main points, a
stance and the ids of the assumptions it relies on. Annotations are separate
audit events that point at their decision, so the agent's own words and the
observer's tags stay distinct.
"""

import json
import os
from dataclasses import dataclass

import httpx

MAX_POINTS = 3
MAX_POINT_CHARS = 200


class AnnotationError(RuntimeError):
    pass


@dataclass(frozen=True)
class AnnotatorConfig:
    base_url: str
    api_key: str
    model: str
    max_reasoning_chars: int = 4000
    batch_size: int = 25
    timeout: float = 60.0
    attempts: int = 3

    @classmethod
    def from_env(cls):
        """Return None unless MIROFISH_ANNOTATOR_ENABLED=true."""
        enabled = os.environ.get("MIROFISH_ANNOTATOR_ENABLED", "false").lower()
        if enabled not in ("true", "false"):
            raise ValueError("MIROFISH_ANNOTATOR_ENABLED must be true or false")
        if enabled == "false":
            return None
        base_url = os.environ.get("ANNOTATOR_BASE_URL") or os.environ.get("LLM_BASE_URL")
        api_key = os.environ.get("ANNOTATOR_API_KEY") or os.environ.get("LLM_API_KEY")
        model = os.environ.get("ANNOTATOR_MODEL_NAME")
        if not (base_url and api_key and model):
            raise ValueError("The annotator needs ANNOTATOR_MODEL_NAME plus ANNOTATOR_BASE_URL and "
                             "ANNOTATOR_API_KEY (or LLM_BASE_URL and LLM_API_KEY)")
        return cls(base_url=base_url.rstrip("/"), api_key=api_key, model=model)


SYSTEM_PROMPT = (
    "You annotate decisions made by agents in a market simulation. For each decision you get the "
    "agent's exposed reasoning when available, plus its stated summary, reasons and observations. "
    "Answer in English with JSON only."
)

INSTRUCTIONS = (
    "For every decision return an object with:\n"
    '- "decision_id": copied exactly from the input;\n'
    f'- "main_points": 1 to {MAX_POINTS} short sentences (under {MAX_POINT_CHARS} characters each) '
    "capturing the key points of the agent's reasoning, preferring the exposed reasoning when present;\n"
    '- "stance": a number from -1 (against the proposal in the question) to 1 (for it); 0 if neutral '
    "or unrelated;\n"
    '- "assumptions": the ids of the listed assumptions this reasoning relies on, or [] if none.\n'
    'Respond as {"annotations": [ ... ]} with exactly one entry per input decision.'
)


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


def validate(raw: dict, decision_ids: list[str], assumption_ids: set[str]) -> list[dict]:
    """Check the model's answer and normalise it; raise AnnotationError if unusable."""
    items = raw.get("annotations") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        raise AnnotationError("Annotator response has no annotations list")
    by_id = {}
    for item in items:
        if not isinstance(item, dict) or item.get("decision_id") not in decision_ids:
            continue
        points = item.get("main_points")
        if isinstance(points, str):
            points = [points]
        if not isinstance(points, list):
            raise AnnotationError("main_points must be a list of text")
        points = [p.strip()[:MAX_POINT_CHARS] for p in points if isinstance(p, str) and p.strip()][:MAX_POINTS]
        stance = item.get("stance")
        if isinstance(stance, bool) or not isinstance(stance, (int, float)) or stance != stance:
            raise AnnotationError("stance must be a number")
        tags = item.get("assumptions") or []
        if not isinstance(tags, list):
            raise AnnotationError("assumptions must be a list")
        by_id[item["decision_id"]] = {
            "decision_id": item["decision_id"],
            "main_points": points,
            "stance": round(max(-1.0, min(1.0, float(stance))), 3),
            "assumptions": sorted({t for t in tags if isinstance(t, str) and t in assumption_ids}),
        }
    missing = [d for d in decision_ids if d not in by_id]
    if missing:
        raise AnnotationError(f"Annotator skipped {len(missing)} decision(s)")
    return [by_id[d] for d in decision_ids]


class Annotator:
    def __init__(self, config: AnnotatorConfig, *, http: httpx.AsyncClient | None = None):
        self.config = config
        self.http = http or httpx.AsyncClient(timeout=config.timeout)
        self._owns_http = http is None

    async def close(self):
        if self._owns_http:
            await self.http.aclose()

    async def annotate(self, decisions: list[dict], assumptions: list[dict],
                       question: str | None = None) -> list[dict]:
        """``decisions`` are dicts with a decision_id and the text fields to read."""
        payload = {
            "question": question or "the main proposal under discussion",
            "assumptions": assumptions,
            "decisions": decisions,
        }
        body = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": INSTRUCTIONS + "\n\nInput:\n" + json.dumps(payload, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
        }
        ids = [d["decision_id"] for d in decisions]
        known = {a["id"] for a in assumptions}
        last_error = None
        for _ in range(self.config.attempts):
            try:
                response = await self.http.post(
                    f"{self.config.base_url}/chat/completions", json=body,
                    headers={"Authorization": f"Bearer {self.config.api_key}"})
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                return validate(json.loads(_strip_fences(content)), ids, known)
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, AnnotationError) as exc:
                # Never echo the URL or key; they may carry credentials.
                last_error = f"{type(exc).__name__}: {exc}" if isinstance(exc, AnnotationError) else type(exc).__name__
        raise AnnotationError(f"Annotation failed after {self.config.attempts} attempts ({last_error})")


def create_annotator():
    config = AnnotatorConfig.from_env()
    return Annotator(config) if config else None
