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
from test_audit_solana import Chain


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
    assert calls[0]["response_format"] == {"type": "json_object"}
    await http.aclose()
