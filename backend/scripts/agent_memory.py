"""Bound how much chat history each OASIS agent sends to the model.

CAMEL agents keep every turn, so the prompt grows each round. A model server with a
fixed context window (Ollama defaults to 4096 tokens) then cuts the oldest part of
the prompt, which holds the system prompt and tool definitions, and agents stop
calling tools. AGENT_MEMORY_WINDOW keeps the system prompt plus that many recent
messages (a turn is usually 3: the feed, the tool call and its result).
"""

import os


def memory_window_from_env():
    value = os.environ.get("AGENT_MEMORY_WINDOW", "").strip()
    if not value:
        return None
    window = int(value)
    if window < 1:
        raise ValueError("AGENT_MEMORY_WINDOW must be a positive integer")
    return window


def limit_agent_memory(agent_graph, window=None):
    """Apply the window to every agent; returns how many agents were changed."""
    window = window if window is not None else memory_window_from_env()
    if window is None:
        return 0
    changed = 0
    for _, agent in agent_graph.get_agents():
        memory = getattr(agent, "memory", None)
        if memory is not None and hasattr(memory, "_window_size"):
            memory._window_size = window
            changed += 1
    return changed
