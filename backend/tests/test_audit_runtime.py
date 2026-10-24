import asyncio
import json
from types import SimpleNamespace

import pytest

from mirofish_audit.records import CaptureError
from mirofish_audit.runtime import AuditRuntime
from mirofish_audit.store import AuditStore


class Tool:
    def __init__(self, func, openai_tool_schema=None):
        self.func = func
        self.schema = openai_tool_schema or {
            "function": {
                "name": "create_post",
                "parameters": {
                    "type": "object",
                    "properties": {"content": {"type": "string"}},
                    "required": ["content"],
                },
            }
        }

    def get_function_name(self):
        return self.schema["function"]["name"]

    def get_openai_tool_schema(self):
        return self.schema

    async def async_call(self, **kwargs):
        return await self.func(**kwargs)


class Agent:
    social_agent_id = 1

    def __init__(self):
        self.calls = []
        self.action_tools = [Tool(self.post)]
        self.tools = {"create_post": self.action_tools[0]}

    async def post(self, **args):
        self.calls.append(args)
        return {"success": True, "post_id": 7}

    def add_tool(self, tool):
        self.tools[tool.get_function_name()] = tool

    async def perform_action_by_data(self, name, **args):
        return await self.post(**args)

    async def _aget_model_response(self, **args):
        return SimpleNamespace(
            output_messages=[
                SimpleNamespace(
                    content=json.dumps(
                        {
                            "answer": "I support this proposal",
                            "decision_summary": "Support a lower cost",
                            "selection_reasons": ["It meets my priorities"],
                            "salient_observations": [],
                        }
                    )
                )
            ]
        )

    async def perform_interview(self, prompt):
        response = await self._aget_model_response(prompt=prompt)
        self.persisted_answer = response.output_messages[0].content
        return {"content": self.persisted_answer, "success": True}


class LLMAction:
    def __init__(self, **args):
        self.args = args


class ManualAction:
    pass


class Env:
    def __init__(self):
        self.agent = Agent()
        self.agent_graph = SimpleNamespace(get_agents=lambda: [(1, self.agent)])

    async def step(self, actions):
        for agent, action in actions.items():
            if isinstance(action, LLMAction):
                await agent.tools["create_post"].async_call(**action.args)
            else:
                await agent.perform_interview("What do you think?")


class Publisher:
    def __init__(self):
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def flush(self, stop):
        self.entered.set()
        await self.release.wait()


@pytest.fixture
def runtime(tmp_path):
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("sim", "genesis", "signer")
    audit = AuditRuntime(
        store, run, None, ["twitter", "reddit"], {1: {"entity_uuid": "entity-1"}}
    )
    audit.publisher = Publisher()
    return audit


def action():
    return LLMAction(
        content="Hello",
        decision_summary="Greet the group",
        selection_reasons=["Start a discussion"],
        salient_observations=[],
    )


@pytest.mark.asyncio
async def test_both_platforms_wait_for_shared_publication(runtime):
    twitter, reddit = Env(), Env()
    runtime.bind(twitter, "twitter", tool_factory=Tool)
    runtime.bind(reddit, "reddit", tool_factory=Tool)
    runtime.begin_round("twitter", 1)
    runtime.begin_round("reddit", 1)
    await twitter.step({twitter.agent: action()})
    await reddit.step({reddit.agent: action()})
    assert twitter.agent.calls == [{"content": "Hello"}]
    first = asyncio.create_task(runtime.end_round("twitter", 1, [1]))
    await asyncio.sleep(0)
    assert not runtime.publisher.entered.is_set()
    second = asyncio.create_task(runtime.end_round("reddit", 1, [1]))
    await runtime.publisher.entered.wait()
    assert not first.done() and not second.done()
    runtime.publisher.release.set()
    await asyncio.gather(first, second)
    events = list(runtime.store.iterate(runtime.run_id))
    assert len([r for r in events if r["kind"] == "decision"]) == 2
    assert all(r.get("entity_uuid") == "entity-1" for r in events if r["agent_id"] == 1)
    assert [r["record_count"] for r in events if r["kind"] == "round_manifest"] == [
        2,
        2,
    ]


@pytest.mark.asyncio
async def test_empty_round_participates_and_invalid_summary_prevents_execution(runtime):
    twitter, reddit = Env(), Env()
    runtime.bind(twitter, "twitter", tool_factory=Tool)
    runtime.bind(reddit, "reddit", tool_factory=Tool)
    runtime.begin_round("twitter", 1)
    runtime.begin_round("reddit", 1)
    pending = asyncio.create_task(runtime.end_round("reddit", 1, []))
    with pytest.raises(CaptureError):
        await twitter.step({twitter.agent: LLMAction(content="invalid")})
    assert twitter.agent.calls == []
    await runtime.abort(CaptureError("Missing summary"))
    with pytest.raises(CaptureError, match="Missing summary"):
        await asyncio.wait_for(pending, timeout=1)


@pytest.mark.asyncio
async def test_interview_keeps_plain_answer_and_waits_for_finality(runtime):
    env = Env()
    runtime.bind(env, "twitter", tool_factory=Tool)
    task = asyncio.create_task(env.step({env.agent: ManualAction()}))
    await runtime.publisher.entered.wait()
    assert env.agent.persisted_answer == "I support this proposal"
    assert not task.done()
    runtime.publisher.release.set()
    await task
    decisions = [
        r for r in runtime.store.iterate(runtime.run_id) if r["kind"] == "decision"
    ]
    assert decisions[0]["action"] == "INTERVIEW"
    assert decisions[0]["selection_reasons"] == ["It meets my priorities"]


@pytest.mark.asyncio
async def test_stop_releases_peer_waiting_at_barrier(runtime):
    runtime.stop = asyncio.Event()
    runtime.begin_round("twitter", 1)
    pending = asyncio.create_task(runtime.end_round("twitter", 1, []))
    await asyncio.sleep(0)
    runtime.stop.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(pending, timeout=1)
