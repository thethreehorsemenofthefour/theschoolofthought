import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from solders.keypair import Keypair

from mirofish_audit import merkle
from mirofish_audit.annotator import AnnotationError, Annotator, AnnotatorConfig, validate
from mirofish_audit.reasoning import extract_reasoning, model_config_from_env, sha256_text
from mirofish_audit.runtime import AuditRuntime
from mirofish_audit.solana import AuditConfig, MemoPublisher, SolanaClient, verify_event, verify_record
from mirofish_audit.store import AuditStore

from test_audit_runtime import Agent, Env, LLMAction, Publisher, Tool
from audit_fixtures import Chain


# ---------- Merkle trees ----------

def ids(n):
    return [sha256_text(str(i)) for i in range(n)]


@pytest.mark.parametrize("size", range(1, 10))
def test_every_leaf_proves_against_the_root(size):
    leaves = ids(size)
    root = merkle.root(leaves)
    for index, leaf in enumerate(leaves):
        assert merkle.verify(leaf, merkle.proof(leaves, index), root)
    assert not merkle.verify(sha256_text("intruder"), merkle.proof(leaves, 0), root)
    assert merkle.tree_hex(leaves)[-1] == [root]


def test_memo_round_trip_and_order_matters():
    leaves = ids(5)
    text = merkle.memo(merkle.root(leaves), 5, 10, 14)
    assert len(text) < 120
    assert merkle.parse_memo(text) == {"root": merkle.root(leaves), "count": 5,
                                       "first_sequence": 10, "last_sequence": 14}
    assert merkle.root(leaves) != merkle.root(list(reversed(leaves)))


def test_store_builds_one_merkle_memo_per_batch(tmp_path):
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("sim", "genesis", "signer")
    records = [store.append(run, "decision", agent_id=i % 2) for i in range(7)]
    assert store.prepare_batch(run, mode="merkle")
    assert not store.prepare_batch(run, mode="merkle")
    batch = store.batch_of(records[3]["event_id"])
    assert batch["mode"] == "merkle"
    assert store.batch_event_ids(batch["batch_id"]) == [r["event_id"] for r in records]
    with store.connect() as db:
        memos = [r[0] for r in db.execute("SELECT memo FROM parts")]
    assert len(memos) == 1 and merkle.parse_memo(memos[0])["root"] == batch["root"]
    assert store.batches(run)[0]["record_count"] == 7


# ---------- Merkle anchoring on (simulated) Solana ----------

@pytest.fixture
def network(tmp_path):
    key = Keypair()
    path = tmp_path / "payer.json"
    path.write_text(json.dumps(list(bytes(key))))
    chain = Chain()
    http = httpx.AsyncClient(transport=httpx.MockTransport(chain.handle))
    client = SolanaClient(AuditConfig(keypair_path=path, poll_seconds=0.001, anchor_mode="merkle"), http=http)
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("sim-1", chain.genesis, str(key.pubkey()))
    return chain, client, store, run


@pytest.mark.asyncio
async def test_many_records_need_one_transaction_and_verify_with_proof(network):
    chain, client, store, run = network
    events = [store.append(run, "decision", agent_id=i, decision_summary="x" * 400) for i in range(40)]
    await MemoPublisher(store, run, client).flush()
    assert len(chain.transactions) == 1
    assert store.status(run)["finalized_records"] == 40
    result = await verify_event(store, run, events[17]["event_id"], client)
    assert result["status"] == "verified" and result["mode"] == "merkle"
    assert merkle.verify(events[17]["event_id"], result["proof"], result["root"])
    await client.http.aclose()


@pytest.mark.asyncio
async def test_pasted_record_with_one_word_changed_is_a_mismatch(network):
    chain, client, store, run = network
    event = store.append(run, "decision", decision_summary="Rivals will not cut fees")
    await MemoPublisher(store, run, client).flush()
    assert (await verify_record(store, run, dict(event), client))["status"] == "verified"
    edited = dict(event, decision_summary="Rivals will cut fees")
    result = await verify_record(store, run, edited, client)
    assert result["status"] == "mismatch" and "changed" in result["reason"]
    forged = dict(edited)
    forged.pop("event_id")
    from mirofish_audit.records import digest
    forged["event_id"] = digest(forged)
    assert (await verify_record(store, run, forged, client))["status"] == "mismatch"
    await client.http.aclose()


@pytest.mark.asyncio
async def test_full_mode_still_works(network):
    chain, client, store, run = network
    client.config = AuditConfig(keypair_path=client.config.keypair_path, poll_seconds=0.001, anchor_mode="full")
    event = store.append(run, "decision", decision_summary="Full records on chain")
    await MemoPublisher(store, run, client).flush()
    result = await verify_event(store, run, event["event_id"], client)
    assert result["status"] == "verified" and result["mode"] == "full"
    await client.http.aclose()


def test_anchor_mode_and_in_flight_from_env(monkeypatch):
    monkeypatch.setenv("MIROFISH_AUDIT_ANCHOR", "full")
    monkeypatch.setenv("SOLANA_MAX_IN_FLIGHT", "12")
    config = AuditConfig.from_env()
    assert config.anchor_mode == "full" and config.max_in_flight == 12
    monkeypatch.setenv("MIROFISH_AUDIT_ANCHOR", "chunks")
    with pytest.raises(ValueError):
        AuditConfig.from_env()


# ---------- Exposed reasoning ----------

def completion(message):
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_reasoning_is_read_from_fields_extras_and_think_tags():
    assert extract_reasoning(completion(SimpleNamespace(reasoning_content="Fees matter", content=""))) == (
        "Fees matter", "reasoning_content")
    extra = SimpleNamespace(content=None, model_extra={"reasoning": "Watch the arbs"})
    assert extract_reasoning(completion(extra)) == ("Watch the arbs", "reasoning")
    tagged = SimpleNamespace(content="<think>Liquidity is thin</think>Posting now")
    assert extract_reasoning(completion(tagged)) == ("Liquidity is thin", "content_tags")
    assert extract_reasoning(completion(SimpleNamespace(content="No reasoning here"))) == (None, None)
    assert extract_reasoning(object()) == (None, None)


def test_model_config_from_env(monkeypatch):
    monkeypatch.delenv("LLM_MODEL_CONFIG", raising=False)
    assert model_config_from_env() is None
    monkeypatch.setenv("LLM_MODEL_CONFIG", '{"extra_body": {"enable_thinking": true}}')
    assert model_config_from_env() == {"extra_body": {"enable_thinking": True}}
    monkeypatch.setenv("LLM_MODEL_CONFIG", "[1]")
    with pytest.raises(ValueError):
        model_config_from_env()


class ReasoningAgent(Agent):
    def _handle_batch_response(self, response):
        return "handled"


class ReasoningEnv(Env):
    def __init__(self):
        self.agent = ReasoningAgent()
        self.agent_graph = SimpleNamespace(get_agents=lambda: [(1, self.agent)])

    async def step(self, actions):
        for agent, action in actions.items():
            # What CAMEL does: the raw completion passes through _handle_batch_response.
            assert agent._handle_batch_response(completion(SimpleNamespace(
                reasoning_content="Rival desks will defend flow", content=""))) == "handled"
            await agent.tools["create_post"].async_call(**action.args)


@pytest.fixture
def runtime(tmp_path):
    store = AuditStore(tmp_path / "audit.sqlite3")
    run = store.create_run("sim", "genesis", "signer")
    audit = AuditRuntime(store, run, None, ["twitter"], {1: {"entity_uuid": "e1", "entity_name": "Rival MM"}})
    audit.publisher = Publisher()
    audit.publisher.release.set()
    return audit


def post_action():
    return LLMAction(content="We will match any fee cut", decision_summary="Defend flow",
                     selection_reasons=["Keep SOL-USDC share"], salient_observations=[])


@pytest.mark.asyncio
async def test_decision_carries_reasoning_hash_and_raw_text_stays_local(runtime):
    env = ReasoningEnv()
    runtime.bind(env, "twitter", tool_factory=Tool)
    runtime.begin_round("twitter", 1)
    await env.step({env.agent: post_action()})
    await runtime.end_round("twitter", 1, [1])
    decision = runtime.store.events(runtime.run_id, kind="decision")[0]
    assert decision["reasoning_sha256"] == sha256_text("Rival desks will defend flow")
    assert decision["reasoning_source"] == "reasoning_content"
    assert "Rival desks will defend flow" not in json.dumps(list(runtime.store.iterate(runtime.run_id)))
    assert runtime.store.reasoning(decision["reasoning_sha256"])["text"] == "Rival desks will defend flow"


# ---------- Annotations ----------

class FakeAnnotator:
    def __init__(self, fail=False):
        self.fail = fail
        self.config = SimpleNamespace(model="tiny-model", batch_size=25, max_reasoning_chars=4000)
        self.seen = []

    async def annotate(self, decisions, assumptions, question):
        self.seen.append((decisions, assumptions, question))
        if self.fail:
            raise AnnotationError("model down")
        return [{"decision_id": d["decision_id"], "main_points": ["Defend flow"], "stance": -0.5,
                 "assumptions": ["A2"]} for d in decisions]

    async def close(self):
        pass


@pytest.mark.asyncio
async def test_round_gets_annotations_before_its_manifest(runtime):
    runtime.record_inputs({"audit_question": "Should we launch a prop AMM?",
                           "audit_assumptions": [{"id": "A2", "text": "Rivals don't cut fees"}]})
    runtime.annotator = FakeAnnotator()
    env = ReasoningEnv()
    runtime.bind(env, "twitter", tool_factory=Tool)
    runtime.begin_round("twitter", 1)
    await env.step({env.agent: post_action()})
    await runtime.end_round("twitter", 1, [1])
    kinds = [r["kind"] for r in runtime.store.iterate(runtime.run_id)]
    assert kinds == ["question", "assumption", "decision", "outcome", "annotation", "round_manifest"]
    events = list(runtime.store.iterate(runtime.run_id))
    annotation = events[4]
    assert annotation["decision_id"] == events[2]["event_id"]
    assert annotation["basis"] == "exposed_reasoning" and annotation["stance"] == -0.5
    assert annotation["assumptions"] == ["A2"] and annotation["agent_id"] is None
    assert events[5]["record_count"] == 3
    sent = runtime.annotator.seen[0][0][0]
    assert sent["exposed_reasoning"] == "Rival desks will defend flow" and sent["agent"] == "Rival MM"


@pytest.mark.asyncio
async def test_annotator_failure_is_recorded_and_the_round_still_closes(runtime):
    runtime.annotator = FakeAnnotator(fail=True)
    env = ReasoningEnv()
    runtime.bind(env, "twitter", tool_factory=Tool)
    runtime.begin_round("twitter", 1)
    await env.step({env.agent: post_action()})
    await runtime.end_round("twitter", 1, [1])
    kinds = [r["kind"] for r in runtime.store.iterate(runtime.run_id)]
    assert kinds == ["decision", "outcome", "annotation_error", "round_manifest"]


def test_list_fields_sent_as_text_are_decoded_and_flagged():
    from mirofish_audit.records import CaptureError, summary_fields

    _, summary = summary_fields({"content": "x", "decision_summary": "Hold back",
                                 "selection_reasons": '["Inventory risk", "Fee war"]',
                                 "salient_observations": "Thin on-chain liquidity"})
    assert summary["selection_reasons"] == ["Inventory risk", "Fee war"]
    assert summary["salient_observations"] == ["Thin on-chain liquidity"]
    assert summary["summary_normalized"] == ["selection_reasons", "salient_observations"]
    _, plain = summary_fields({"decision_summary": "Hold", "selection_reasons": ["Risk"],
                               "salient_observations": []})
    assert "summary_normalized" not in plain
    with pytest.raises(CaptureError):
        summary_fields({"decision_summary": "Hold", "selection_reasons": "[]", "salient_observations": []})


class CamelLikeEnv(Env):
    """CAMEL turns a tool exception into a tool result instead of raising it."""

    async def step(self, actions):
        from mirofish_audit.records import CaptureError

        for agent, action in actions.items():
            try:
                await agent.tools["create_post"].async_call(**action.args)
            except CaptureError:
                pass


@pytest.mark.asyncio
async def test_non_strict_mode_records_rejection_and_keeps_the_round(runtime, monkeypatch):
    from mirofish_audit.records import CaptureError

    env = CamelLikeEnv()
    runtime.bind(env, "twitter", tool_factory=Tool)
    runtime.begin_round("twitter", 1)
    with pytest.raises(CaptureError):  # strict by default
        await env.step({env.agent: LLMAction(content="no summary")})
    monkeypatch.setenv("MIROFISH_AUDIT_STRICT", "false")
    runtime.begin_round("twitter", 2)
    await env.step({env.agent: LLMAction(content="no summary")})
    await runtime.end_round("twitter", 2, [1])
    assert env.agent.calls == []  # the rejected action never ran
    kinds = [r["kind"] for r in runtime.store.events(runtime.run_id, round_num=2, limit=100)]
    assert "capture_error" in kinds and kinds[-1] == "round_manifest"


def test_inputs_are_validated(runtime):
    with pytest.raises(ValueError, match="Duplicate"):
        runtime.record_inputs({"audit_assumptions": [{"id": "A1", "text": "a"}, {"id": "A1", "text": "b"}]})
    with pytest.raises(ValueError):
        runtime.record_inputs({"audit_forecasts": [{"text": "no id"}]})


def test_annotation_validation_normalises_and_rejects():
    raw = {"annotations": [{"decision_id": "d1", "main_points": "One point", "stance": 3,
                            "assumptions": ["A1", "unknown"]}]}
    assert validate(raw, ["d1"], {"A1"}) == [{"decision_id": "d1", "main_points": ["One point"],
                                             "stance": 1.0, "assumptions": ["A1"]}]
    with pytest.raises(AnnotationError):
        validate({"annotations": []}, ["d1"], set())
    with pytest.raises(AnnotationError):
        validate({"annotations": [{"decision_id": "d1", "main_points": [], "stance": "high"}]}, ["d1"], set())


@pytest.mark.asyncio
async def test_annotator_calls_an_openai_compatible_endpoint_and_retries():
    calls = []

    async def handle(request):
        calls.append(json.loads(request.content))
        if len(calls) == 1:
            return httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})
        body = {"annotations": [{"decision_id": "d1", "main_points": ["Thin liquidity"], "stance": 0.4,
                                 "assumptions": ["A1"]}]}
        return httpx.Response(200, json={"choices": [{"message": {"content": "```json\n" + json.dumps(body) + "\n```"}}]})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    annotator = Annotator(AnnotatorConfig(base_url="https://llm.test/v1", api_key="k", model="small"), http=http)
    result = await annotator.annotate([{"decision_id": "d1"}], [{"id": "A1", "text": "Volume holds"}], "Enter?")
    assert result[0]["stance"] == 0.4 and len(calls) == 2
    schema = calls[0]["response_format"]["json_schema"]["schema"]["properties"]["annotations"]
    assert calls[0]["response_format"]["type"] == "json_schema"
    assert schema["minItems"] == schema["maxItems"] == 1
    assert schema["items"]["properties"]["decision_id"]["enum"] == ["d1"]
    assert schema["items"]["properties"]["assumptions"]["items"]["enum"] == ["A1"]
    await http.aclose()


@pytest.mark.asyncio
async def test_annotator_keeps_partial_batches_and_retries_missing_decisions_alone():
    calls = []

    def answer(*ids):
        body = {"annotations": [{"decision_id": i, "main_points": ["Point"], "stance": 0.2, "assumptions": []}
                                for i in ids]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(body)}}]})

    async def handle(request):
        sent = [d["decision_id"] for d in json.loads(json.loads(request.content)["messages"][1]["content"]
                                                     .split("Input:\n", 1)[1])["decisions"]]
        calls.append(sent)
        if len(sent) > 1:
            return answer(sent[0])  # a small model drops the rest of the batch
        return answer(*sent)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    annotator = Annotator(AnnotatorConfig(base_url="https://llm.test/v1", api_key="k", model="small"), http=http)
    result = await annotator.annotate([{"decision_id": "d1"}, {"decision_id": "d2"}, {"decision_id": "d3"}], [])
    assert [r["decision_id"] for r in result] == ["d1", "d2", "d3"]
    assert calls == [["d1", "d2", "d3"], ["d2"], ["d3"]]
    await http.aclose()


@pytest.mark.asyncio
async def test_partial_annotation_records_annotations_and_an_error_for_the_rest(runtime):
    from mirofish_audit.annotator import PartialAnnotation

    class HalfAnnotator(FakeAnnotator):
        async def annotate(self, decisions, assumptions, question):
            first, rest = decisions[0], decisions[1:]
            raise PartialAnnotation("skipped", [{"decision_id": first["decision_id"], "main_points": ["A"],
                                                 "stance": 0.0, "assumptions": []}],
                                    [d["decision_id"] for d in rest])

    runtime.annotator = HalfAnnotator()
    env = ReasoningEnv()
    runtime.bind(env, "twitter", tool_factory=Tool)
    runtime.begin_round("twitter", 1)
    await env.step({env.agent: post_action()})
    await env.step({env.agent: post_action()})
    await runtime.end_round("twitter", 1, [1])
    events = list(runtime.store.iterate(runtime.run_id))
    kinds = [r["kind"] for r in events]
    assert kinds.count("annotation") == 1 and kinds.count("annotation_error") == 1
    error = next(r for r in events if r["kind"] == "annotation_error")
    decisions = [r["event_id"] for r in events if r["kind"] == "decision"]
    assert error["decision_ids"] == decisions[1:] and kinds[-1] == "round_manifest"


@pytest.mark.asyncio
async def test_annotator_retries_the_same_batch_after_a_timeout():
    calls = []

    async def handle(request):
        sent = [d["decision_id"] for d in json.loads(json.loads(request.content)["messages"][1]["content"]
                                                     .split("Input:\n", 1)[1])["decisions"]]
        calls.append(sent)
        if len(calls) == 1:
            raise httpx.ReadTimeout("queued too long")
        body = {"annotations": [{"decision_id": i, "main_points": ["P"], "stance": 0, "assumptions": []} for i in sent]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(body)}}]})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    annotator = Annotator(AnnotatorConfig(base_url="https://llm.test/v1", api_key="k", model="small"), http=http)
    result = await annotator.annotate([{"decision_id": "d1"}, {"decision_id": "d2"}], [])
    assert len(result) == 2 and calls == [["d1", "d2"], ["d1", "d2"]]
    await http.aclose()


def test_annotator_timeout_is_configurable(monkeypatch):
    monkeypatch.setenv("MIROFISH_ANNOTATOR_ENABLED", "true")
    monkeypatch.setenv("ANNOTATOR_MODEL_NAME", "small")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("ANNOTATOR_TIMEOUT_SECONDS", "240")
    assert AnnotatorConfig.from_env().timeout == 240.0


@pytest.mark.asyncio
async def test_annotator_falls_back_to_json_mode_when_schemas_are_rejected():
    formats = []

    async def handle(request):
        body = json.loads(request.content)
        formats.append(body["response_format"]["type"])
        if body["response_format"]["type"] == "json_schema":
            return httpx.Response(400, json={"error": "response_format json_schema not supported"})
        answer = {"annotations": [{"decision_id": "d1", "main_points": ["P"], "stance": 0, "assumptions": []}]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    annotator = Annotator(AnnotatorConfig(base_url="https://llm.test/v1", api_key="k", model="small"), http=http)
    assert len(await annotator.annotate([{"decision_id": "d1"}], [])) == 1
    assert len(await annotator.annotate([{"decision_id": "d1"}], [])) == 1
    assert formats == ["json_schema", "json_object", "json_object"]
    await http.aclose()


@pytest.mark.asyncio
async def test_decisions_view_joins_outcome_annotation_and_question(runtime):
    from mirofish_audit import dashboard

    runtime.record_inputs({"audit_question": "Launch the prop AMM?",
                           "audit_assumptions": [{"id": "A2", "text": "Rivals don't cut fees"}]})
    runtime.annotator = FakeAnnotator()
    env = ReasoningEnv()
    runtime.bind(env, "twitter", tool_factory=Tool)
    runtime.begin_round("twitter", 1)
    await env.step({env.agent: post_action()})
    await runtime.end_round("twitter", 1, [1])
    view = dashboard.decisions_view(runtime.store, runtime.run_id)
    assert view["question"] == "Launch the prop AMM?"
    assert view["assumptions"] == [{"id": "A2", "text": "Rivals don't cut fees"}]
    [decision] = view["decisions"]
    assert decision["action"] == "CREATE_POST" and decision["round"] == 1 and decision["entity_uuid"] == "e1"
    assert decision["content"] == "We will match any fee cut" and decision["decision_summary"] == "Defend flow"
    assert decision["outcome"]["known"] is True
    assert decision["annotation"]["stance"] == -0.5 and decision["annotation"]["assumptions"] == ["A2"]
    assert decision["has_reasoning"] is True
    assert decision["block"] is None or decision["block"]["index"] == 0


def test_block_labels_use_mirofish_world_names():
    from mirofish_audit.dashboard import _label

    both = [{"platform": "twitter", "round_num": 3, "kind": "decision"}, {"platform": "reddit", "round_num": 3, "kind": "decision"}]
    assert _label(both) == "Round 3"
    assert _label([{"platform": "reddit", "round_num": 2, "kind": "decision"}]) == "Round 2 · Topic Community"
    assert _label([{"platform": "system", "round_num": -1, "kind": "run_start"}]) == "Setup"


def test_interview_and_closing_blocks_are_named():
    from mirofish_audit.dashboard import _label

    interview = [{"platform": "reddit", "round_num": 11, "kind": "decision"}, {"platform": "reddit", "round_num": 11, "kind": "command_manifest"}]
    assert _label(interview) == "Interview · Topic Community"
    assert _label([{"platform": "system", "round_num": -1, "kind": "recovery_manifest"}]) == "Run closed"


def test_influence_counts_reactions_to_other_agents_content():
    from mirofish_audit.dashboard import influence_of

    post = {"event_id": "p", "agent_id": 1, "platform": "reddit", "action": "CREATE_POST", "summary_source": "model", "source_references": []}
    comment = {"event_id": "c", "agent_id": 2, "platform": "reddit", "action": "CREATE_COMMENT", "summary_source": "model",
               "source_references": [{"platform": "reddit", "kind": "post", "id": "6", "relation": "create_comment"}]}
    like = {"event_id": "l", "agent_id": 3, "platform": "reddit", "action": "LIKE_POST", "summary_source": "model",
            "source_references": [{"platform": "reddit", "kind": "post", "id": "6", "relation": "like_post"}]}
    self_reply = {"event_id": "s", "agent_id": 1, "platform": "reddit", "action": "CREATE_COMMENT", "summary_source": "model",
                  "source_references": [{"platform": "reddit", "kind": "post", "id": "6", "relation": "create_comment"}]}
    outcomes = {"p": {"result": {"post_id": 6}}, "c": {"result": {"comment_id": 1}}, "l": {"result": {"post_id": 6}}}
    result = influence_of([post, comment, like, self_reply], outcomes)
    edges = {(e["source"], e["target"]): e for e in result["edges"]}
    assert edges[(1, 2)]["weight"] == 3 and edges[(1, 3)]["weight"] == 1 and (1, 1) not in edges
    assert result["reactions"] == {"p": ["c", "l"]}  # the liked post stays the author's; no self-replies
    assert result["agents"]["2"] == {"decisions": 1, "reactive": 1} and result["agents"]["1"] == {"decisions": 2, "reactive": 0}
