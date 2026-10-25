"""Which model answers which role, under the profile picked on the landing page.

Roles (the gateway reads them from the X-GoT-Role header, or from the request itself):
- orchestrator: research planning and brief writing, the report agent
- structured:   report and config JSON
- agents:       simulated agents' turns (tool calls)
- annotator:    the observer that tags each recorded decision
- summarizer:   per-source fact extraction during research
- knowledge_graph: Graphiti's graph updates
- text:         anything else

Profiles:
- gemini: Gemini 3.1 Flash Lite (gemini:<model> names go to Google's OpenAI-compatible API, thinking off).
  The gateway leaves each caller's own model name alone (LLM_MODEL_NAME, ANNOTATOR_MODEL_NAME,
  GRAPHITI_LLM_MODEL); the table here only reports them. NVIDIA (nim:) is the fallback.
- better: GPT-5.6 Luna on the Responses endpoint, with reasoning effort per role: high
  for the orchestrator, medium for structured output and summaries, low for the
  high-volume roles (agents' turns, the per-decision annotator, graph updates).

The choice is stored in uploads/settings.json so it survives restarts and reaches the
simulation subprocesses, which call through the same gateway.
"""

from __future__ import annotations

import json
import os
import threading

ROLES = ("orchestrator", "structured", "agents", "annotator", "summarizer", "knowledge_graph", "text")
SETTINGS = os.path.join(os.path.dirname(__file__), "..", "..", "uploads", "settings.json")
_LOCK = threading.Lock()


DEFAULT_MODEL = "gemini:gemini-3.1-flash-lite"
REMOTE = ("gemini:", "nim:")


def _model(var: str, default: str) -> str:
    model = os.environ.get(var, "")
    return model if model.startswith(REMOTE) else default


def profiles() -> dict:
    main = _model("LLM_MODEL_NAME", DEFAULT_MODEL)
    better = "better:" + os.environ.get("BETTER_MODEL", "gpt-5.6-luna")
    return {
        # Each component keeps the model its own setting names (.env), Gemini by default
        "gemini": {
            "label": "Gemini",
            "description": "Gemini 3.1 Flash Lite with thinking off; each part uses the model set in .env.",
            "roles": {"orchestrator": [main, None], "structured": [main, None], "agents": [main, None],
                      "text": [main, None], "summarizer": [main, None],
                      "annotator": [_model("ANNOTATOR_MODEL_NAME", main), None],
                      "knowledge_graph": [_model("GRAPHITI_LLM_MODEL", main), None]},
        },
        "better": {
            "label": "Better models",
            "description": "GPT-5.6 Luna with hosted web search; reasoning effort set per role.",
            "roles": {"orchestrator": [better, "high"], "structured": [better, "medium"], "summarizer": [better, "medium"],
                      "agents": [better, "low"], "annotator": [better, "low"], "text": [better, "low"],
                      "knowledge_graph": [better, "low"]},
        },
    }


def active() -> str:
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            name = json.load(f).get("model_profile")
    except (OSError, ValueError):
        name = None
    if name == "nvidia":  # the profile was renamed when Gemini replaced NVIDIA
        name = "gemini"
    return name if name in profiles() else os.environ.get("MODEL_PROFILE", "gemini")


def set_active(name: str) -> str:
    if name not in profiles():
        raise ValueError(f"Unknown model profile: {name}")
    with _LOCK:
        data = {}
        try:
            with open(SETTINGS, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            pass
        data["model_profile"] = name
        os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    return name


def target(role: str, profile: str | None = None) -> tuple[str, str | None]:
    """(model name, reasoning effort) for a role under a profile (default: the active one)."""
    table = profiles()[profile or active()]["roles"]
    model, effort = table.get(role) or table["text"]
    return model, effort
