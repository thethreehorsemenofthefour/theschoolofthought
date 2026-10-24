"""Small, deterministic records; no provider-internal reasoning is collected."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any


def canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class CaptureError(RuntimeError):
    """A selected action lacks a valid explicit decision summary."""


def _as_list(value):
    """Small models often send a list as JSON text or as one sentence.

    Returns ``(value, normalized)``. Anything that is not clearly a list of text is
    returned unchanged so validation still rejects it.
    """
    if not isinstance(value, str):
        return value, False
    text = value.strip()
    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except ValueError:
            return value, False
        return (parsed, True) if isinstance(parsed, list) else (value, False)
    return ([text] if text else []), True


def summary_fields(arguments: dict) -> tuple[dict, dict]:
    """Validate audit fields and separate them from platform tool arguments."""
    args = dict(arguments)
    summary = {
        key: args.pop(key, None)
        for key in ("decision_summary", "selection_reasons", "salient_observations")
    }
    normalized = []
    for key in ("selection_reasons", "salient_observations"):
        summary[key], changed = _as_list(summary[key])
        if changed:
            normalized.append(key)
    if (
        not isinstance(summary["decision_summary"], str)
        or not summary["decision_summary"].strip()
    ):
        raise CaptureError("decision_summary must be nonempty text")
    for key in ("selection_reasons", "salient_observations"):
        items = summary[key]
        if not isinstance(items, list) or any(
            not isinstance(x, str) or not x.strip() for x in items
        ):
            raise CaptureError(f"{key} must be a list of nonempty strings")
    if not summary["selection_reasons"]:
        raise CaptureError("selection_reasons must contain at least one stated reason")
    if len(canonical(arguments)) > 1024 * 1024:
        raise CaptureError(
            "Decision summary and action arguments exceed the 1 MiB record limit"
        )
    if normalized:
        # Recorded so the trail shows the model's list arrived as text and was decoded.
        summary["summary_normalized"] = normalized
    return args, summary


def target_references(platform: str, action: str, args: dict) -> list[dict]:
    """References are explicit targets, not inferred psychological influence."""
    references = []
    for key, kind in (
        ("post_id", "post"),
        ("quoted_id", "post"),
        ("comment_id", "comment"),
        ("followee_id", "agent"),
        ("follow_id", "agent"),
        ("mutee_id", "agent"),
    ):
        if args.get(key) is not None:
            references.append(
                {
                    "platform": platform,
                    "kind": kind,
                    "id": str(args[key]),
                    "relation": action.lower(),
                }
            )
    return references


def graph_edges(record: dict):
    event_id = record["event_id"]
    if record.get("previous_id"):
        yield {"source": record["previous_id"], "target": event_id, "type": "precedes"}
    if record.get("decision_id"):
        yield {"source": record["decision_id"], "target": event_id, "type": "outcome"}
    for parent_id in record.get("context_parent_ids", []):
        yield {"source": parent_id, "target": event_id, "type": "context_input"}
    if record.get("kind") == "swarm_spawn":
        for member in record.get("agents", []):
            yield {
                "source": record["decision_id"],
                "target": f"agent:{record['run_id']}:{record['platform']}:{member['agent_id']}",
                "type": "spawned",
            }
    if record.get("agent_id") is not None:
        agent = f"agent:{record['run_id']}:{record['platform']}:{record['agent_id']}"
        yield {"source": agent, "target": event_id, "type": "authored"}
    for ref in record.get("source_references", []):
        target = f"{ref['kind']}:{record['run_id']}:{ref['platform']}:{ref['id']}"
        yield {"source": event_id, "target": target, "type": ref["relation"]}
    for key, kind in (
        ("post_id", "post"),
        ("new_post_id", "post"),
        ("comment_id", "comment"),
    ):
        result = record.get("result", {})
        if isinstance(result, dict) and result.get(key) is not None:
            yield {
                "source": event_id,
                "target": f"{kind}:{record['run_id']}:{record['platform']}:{result[key]}",
                "type": "produced"
                if record.get("action")
                in ("CREATE_POST", "CREATE_COMMENT", "QUOTE_POST")
                else "references",
            }
