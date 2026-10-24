import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from agent_memory import limit_agent_memory, memory_window_from_env  # noqa: E402


class Graph:
    def __init__(self, agents):
        self.agents = agents

    def get_agents(self):
        return list(enumerate(self.agents))


def test_window_applies_to_every_agent_memory(monkeypatch):
    agents = [SimpleNamespace(memory=SimpleNamespace(_window_size=None)) for _ in range(3)]
    monkeypatch.setenv("AGENT_MEMORY_WINDOW", "6")
    assert limit_agent_memory(Graph(agents)) == 3
    assert {a.memory._window_size for a in agents} == {6}


def test_unset_window_leaves_agents_alone(monkeypatch):
    monkeypatch.delenv("AGENT_MEMORY_WINDOW", raising=False)
    agent = SimpleNamespace(memory=SimpleNamespace(_window_size=None))
    assert limit_agent_memory(Graph([agent])) == 0 and agent.memory._window_size is None


def test_window_must_be_positive(monkeypatch):
    monkeypatch.setenv("AGENT_MEMORY_WINDOW", "0")
    with pytest.raises(ValueError):
        memory_window_from_env()


def test_camel_memory_keeps_system_prompt_and_last_messages():
    from camel.memories import ChatHistoryMemory, MemoryRecord, ScoreBasedContextCreator
    from camel.messages import BaseMessage
    from camel.types import ModelType, OpenAIBackendRole
    from camel.utils import OpenAITokenCounter

    memory = ChatHistoryMemory(ScoreBasedContextCreator(OpenAITokenCounter(ModelType.GPT_4O_MINI), 100_000))
    memory.write_record(MemoryRecord(message=BaseMessage.make_assistant_message("sys", "SYSTEM PROMPT"),
                                     role_at_backend=OpenAIBackendRole.SYSTEM, timestamp=0.0))
    for i in range(10):
        memory.write_record(MemoryRecord(message=BaseMessage.make_user_message("u", f"feed {i}"),
                                         role_at_backend=OpenAIBackendRole.USER, timestamp=float(i + 1)))
    limit_agent_memory(Graph([SimpleNamespace(memory=memory)]), 3)
    messages, _ = memory.get_context()
    assert [m["content"] for m in messages] == ["SYSTEM PROMPT", "feed 7", "feed 8", "feed 9"]
