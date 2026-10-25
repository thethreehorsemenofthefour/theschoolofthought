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


class PartialAnnotation(AnnotationError):
    """Some decisions were annotated; ``missing`` lists the decision ids that were not."""

    def __init__(self, message: str, results: list[dict], missing: list[str]):
        super().__init__(message)
        self.results, self.missing = results, missing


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
        # A local server shared with the agents and the graph can queue a request for minutes.
        timeout = float(os.environ.get("ANNOTATOR_TIMEOUT_SECONDS", "180"))
        if timeout <= 0:
            raise ValueError("ANNOTATOR_TIMEOUT_SECONDS must be positive")
        return cls(base_url=base_url.rstrip("/"), api_key=api_key, model=model, timeout=timeout)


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
    # Without the guidance on leanings, GPT models scored nearly every hedged decision 0.0
    '- "stance": how this decision leans on the question, from -1 to 1. 1 means fully for the proposal as '
    "stated in the question; -1 means fully against it (it prefers an alternative, waiting or not acting, or "
    "argues the proposal will fail). Use the whole range: a mild lean is 0.2 to 0.4 either way, a clear one 0.5 "
    "to 0.8. Reservations, conditions or calls for more evidence lean slightly against (-0.1 to -0.3) unless the "
    "agent still backs the proposal. Use exactly 0 only when the decision says nothing that bears on the question;\n"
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


def _collect(raw: dict, decision_ids: list[str], assumption_ids: set[str], *, lenient: bool) -> dict:
    """Normalise the model's annotations by decision id. Lenient mode skips unusable items."""
    items = raw.get("annotations") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        raise AnnotationError("Annotator response has no annotations list")
    by_id = {}
    for item in items:
        if not isinstance(item, dict) or item.get("decision_id") not in decision_ids:
            continue
        try:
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
        except AnnotationError:
            if lenient:
                continue
            raise
        by_id[item["decision_id"]] = {
            "decision_id": item["decision_id"],
            "main_points": points,
            "stance": round(max(-1.0, min(1.0, float(stance))), 3),
            "assumptions": sorted({t for t in tags if isinstance(t, str) and t in assumption_ids}),
        }
    return by_id


def validate(raw: dict, decision_ids: list[str], assumption_ids: set[str]) -> list[dict]:
    """Check the model's answer and normalise it; raise AnnotationError if unusable."""
    by_id = _collect(raw, decision_ids, assumption_ids, lenient=False)
    missing = [d for d in decision_ids if d not in by_id]
    if missing:
        raise AnnotationError(f"Annotator skipped {len(missing)} decision(s)")
    return [by_id[d] for d in decision_ids]


def response_schema(decision_ids: list[str], assumption_ids: list[str]) -> dict:
    """JSON schema for one answer: exactly one entry per decision, only known ids."""
    tags = {"type": "array", "items": {"type": "string", "enum": assumption_ids}} if assumption_ids \
        else {"type": "array", "maxItems": 0}
    item = {
        "type": "object",
        "required": ["decision_id", "main_points", "stance", "assumptions"],
        "properties": {
            "decision_id": {"type": "string", "enum": decision_ids},
            "main_points": {"type": "array", "minItems": 1, "maxItems": MAX_POINTS, "items": {"type": "string"}},
            "stance": {"type": "number"},
            "assumptions": tags,
        },
    }
    return {
        "type": "object",
        "required": ["annotations"],
        "properties": {"annotations": {"type": "array", "minItems": len(decision_ids),
                                       "maxItems": len(decision_ids), "items": item}},
    }


class Annotator:
    def __init__(self, config: AnnotatorConfig, *, http: httpx.AsyncClient | None = None):
        self.config = config
        self.http = http or httpx.AsyncClient(timeout=config.timeout)
        self._owns_http = http is None
        # Constrained decoding keeps small models' JSON valid. Providers that reject
        # json_schema are asked for plain JSON instead from then on.
        self._schema = True

    async def close(self):
        if self._owns_http:
            await self.http.aclose()

    async def _request(self, decisions: list[dict], assumptions: list[dict], question: str | None) -> dict:
        payload = {
            "question": question or "the main proposal under discussion",
            "assumptions": assumptions,
            "decisions": decisions,
        }
        ids = [d["decision_id"] for d in decisions]
        body = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": INSTRUCTIONS + "\n\nInput:\n" + json.dumps(payload, ensure_ascii=False)},
            ],
            "temperature": 0,
        }
        while True:
            body["response_format"] = (
                {"type": "json_schema", "json_schema": {
                    "name": "annotations", "schema": response_schema(ids, [a["id"] for a in assumptions])}}
                if self._schema else {"type": "json_object"})
            response = await self.http.post(
                f"{self.config.base_url}/chat/completions", json=body,
                headers={"Authorization": f"Bearer {self.config.api_key}"})
            if self._schema and response.status_code in (400, 422):
                self._schema = False
                continue
            break
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return _collect(json.loads(_strip_fences(content)), [d["decision_id"] for d in decisions],
                        {a["id"] for a in assumptions}, lenient=True)

    async def annotate(self, decisions: list[dict], assumptions: list[dict],
                       question: str | None = None) -> list[dict]:
        """``decisions`` are dicts with a decision_id and the text fields to read.

        The first attempt sends the whole batch. Small models often drop entries from a
        batch or garble a long answer, so once the model has answered badly, later
        attempts send each decision that is still missing on its own. Transport
        failures (timeouts, server errors) retry the same group instead, so a busy
        server is not hit with one request per decision. Valid annotations are kept
        across attempts; if some decisions still have none, PartialAnnotation carries
        the ones that worked.
        """
        ids = [d["decision_id"] for d in decisions]
        done: dict[str, dict] = {}
        pending = list(decisions)
        last_error = None
        split = False
        for _ in range(self.config.attempts):
            transport_failed = False
            for group in ([[d] for d in pending] if split else [pending]):
                try:
                    found = await self._request(group, assumptions, question)
                except httpx.HTTPError as exc:
                    # Never echo the URL or key; they may carry credentials.
                    last_error, transport_failed = type(exc).__name__, True
                    break
                except (KeyError, IndexError, TypeError, ValueError, AnnotationError) as exc:
                    last_error = f"{type(exc).__name__}: {exc}" if isinstance(exc, AnnotationError) else type(exc).__name__
                    continue
                done.update(found)
                skipped = sum(1 for d in group if d["decision_id"] not in found)
                if skipped:
                    last_error = f"AnnotationError: Annotator skipped {skipped} decision(s)"
            pending = [d for d in decisions if d["decision_id"] not in done]
            if not pending:
                break
            split = split or not transport_failed
        results = [done[i] for i in ids if i in done]
        if pending:
            message = f"Annotation failed after {self.config.attempts} attempts ({last_error})"
            if results:
                raise PartialAnnotation(message, results, [d["decision_id"] for d in pending])
            raise AnnotationError(message)
        return results


def create_annotator():
    config = AnnotatorConfig.from_env()
    return Annotator(config) if config else None
