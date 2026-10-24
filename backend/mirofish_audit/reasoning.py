"""Reasoning that a model provider chooses to expose, plus opt-in model settings.

Only text a provider deliberately returns is captured: a ``reasoning_content``
or ``reasoning`` field on the message, or ``<think>``/``<thought>`` blocks in
the content. The raw text stays in the local store; decision records carry its
SHA-256 so it can be checked later without being published.
"""

import hashlib
import json
import os
import re

REASONING_FIELDS = ("reasoning_content", "reasoning")
_TAGGED = re.compile(r"<(think|thought)>(.*?)</\1>", re.S | re.I)


def model_config_from_env():
    """Extra OpenAI-compatible request settings from ``LLM_MODEL_CONFIG``.

    Example: ``{"extra_body": {"enable_thinking": true}}`` or
    ``{"reasoning_effort": "low"}``. Returns None when unset so CAMEL keeps its
    defaults.
    """
    raw = os.environ.get("LLM_MODEL_CONFIG", "").strip()
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except ValueError as exc:
        raise ValueError("LLM_MODEL_CONFIG must be a JSON object") from exc
    if not isinstance(value, dict):
        raise ValueError("LLM_MODEL_CONFIG must be a JSON object")
    return value


def _field(message, name):
    if isinstance(message, dict):
        return message.get(name)
    value = getattr(message, name, None)
    if value is None:
        extra = getattr(message, "model_extra", None) or {}
        value = extra.get(name)
    return value


def extract_reasoning(completion):
    """Return ``(text, source)`` for reasoning the provider exposed, else ``(None, None)``."""
    choices = getattr(completion, "choices", None) or []
    parts, source = [], None
    for choice in choices:
        message = getattr(choice, "message", None)
        if message is None:
            continue
        for name in REASONING_FIELDS:
            value = _field(message, name)
            if isinstance(value, str) and value.strip():
                parts.append(value.strip())
                source = source or name
                break
        else:
            content = _field(message, "content")
            if isinstance(content, str):
                tagged = [m.group(2).strip() for m in _TAGGED.finditer(content)]
                tagged = [t for t in tagged if t]
                if tagged:
                    parts.extend(tagged)
                    source = source or "content_tags"
    if not parts:
        return None, None
    return "\n\n".join(parts), source


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
