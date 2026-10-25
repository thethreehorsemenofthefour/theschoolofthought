"""Exact token use of every model call that goes through the gateway.

Each answered call appends one line to backend/logs/llm_usage.jsonl (LLM_USAGE_LOG
overrides the path) with the provider, model, caller kind and the token counts the
provider returned. summarize() adds them up over a time window, which is how a run's
total is reported: everything between its start and the next run's start.

Times are local and naive (datetime.now()), like the runs' started_at.
"""

import json
import os
import threading
from collections import defaultdict
from datetime import datetime, timezone

_LOCK = threading.Lock()
DEFAULT_LOG = os.path.join(os.path.dirname(__file__), "..", "..", "logs", "llm_usage.jsonl")
GRAPH_MARKER = "respond with a json object in the following format"


def log_path() -> str:
    return os.path.abspath(os.environ.get("LLM_USAGE_LOG") or DEFAULT_LOG)


ROLES = ("orchestrator", "structured", "agents", "annotator", "summarizer", "knowledge_graph", "text")


def caller_kind(body: dict, role: str | None = None) -> str:
    """Which part of the app made the call: its declared role, else read from the request."""
    if role in ROLES:
        return role
    if body.get("tools"):
        return "agents"
    fmt = body.get("response_format") or {}
    schema_name = ((fmt.get("json_schema") or {}).get("name") or "").lower()
    text = " ".join(str(m.get("content") or "") for m in body.get("messages") or [] if isinstance(m, dict)).lower()
    if schema_name == "annotations" or ('"annotations"' in text and "stance" in text):
        return "annotator"
    if GRAPH_MARKER in text:
        return "knowledge_graph"
    if fmt:
        return "structured"  # report and config generators, other JSON requests
    return "text"


def record(provider: str, model: str, kind: str, response: dict) -> dict | None:
    """Append one call's usage; returns the entry, or None when the provider sent no usage."""
    usage = (response or {}).get("usage") if isinstance(response, dict) else None
    if not isinstance(usage, dict):
        return None
    details = usage.get("completion_tokens_details") or {}
    entry = {
        "t": datetime.now().isoformat(timespec="seconds"),
        "provider": provider,
        "model": model,
        "kind": kind,
        "prompt": int(usage.get("prompt_tokens") or 0),
        "completion": int(usage.get("completion_tokens") or 0),
        "reasoning": int(details.get("reasoning_tokens") or 0) if isinstance(details, dict) else 0,
    }
    path = log_path()
    with _LOCK:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    return entry


def _local(value) -> datetime | None:
    """Parse an ISO time; aware times are converted to local naive time."""
    if not value:
        return None
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone().replace(tzinfo=None) if t.tzinfo else t


def summarize(since=None, until=None) -> dict:
    """Totals over [since, until): calls, prompt/completion tokens, by provider, kind and model."""
    start, end = _local(since), _local(until)
    zero = lambda: {"calls": 0, "prompt": 0, "completion": 0, "reasoning": 0}  # noqa: E731
    total = zero()
    groups = {"provider": defaultdict(zero), "kind": defaultdict(zero), "model": defaultdict(zero)}
    path = log_path()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("event"):
                    continue  # markers, not calls
                t = _local(e.get("t"))
                if t is None or (start and t < start) or (end and t >= end):
                    continue
                for bucket in [total] + [groups[g][e.get(g) or "unknown"] for g in groups]:
                    bucket["calls"] += 1
                    bucket["prompt"] += e.get("prompt", 0)
                    bucket["completion"] += e.get("completion", 0)
                    bucket["reasoning"] += e.get("reasoning", 0)
    total["total"] = total["prompt"] + total["completion"]
    out = {"since": since, "until": until, **total}
    for g, buckets in groups.items():
        out[f"by_{g}"] = {k: dict(v, total=v["prompt"] + v["completion"]) for k, v in buckets.items()}
    return out


def mark_started() -> None:
    """Note that logging is on (written when the gateway starts), so runs after it get full totals."""
    path = log_path()
    with _LOCK:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": datetime.now().isoformat(timespec="seconds"), "event": "logging_started"}) + "\n")


def first_logged():
    """UTC time logging first started (or of the first call), or None when there is no log yet."""
    path = log_path()
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                t = _local(json.loads(line).get("t"))
            except ValueError:
                continue
            if t:
                return t.astimezone(timezone.utc)
    return None
