"""The model gateway: only ':free' models reach OpenRouter; busy models rotate; quota falls back locally."""

import json

import pytest
from flask import Flask

from app.api import llm_gateway as gw


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.content = json.dumps(body).encode()
        self.headers = {"Content-Type": "application/json"}
        self.text = self.content.decode()

    def json(self):
        return self._body


OK = {"choices": [{"message": {"role": "assistant", "content": "ok"}}]}
BUSY = {"error": {"code": 429, "message": "Provider returned error", "metadata": {"raw": "temporarily rate-limited upstream"}}}
DAILY = {"error": {"code": 429, "message": "Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000"}}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_USAGE_LOG", str(tmp_path / "usage.jsonl"))  # never the real log
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setenv("OPENROUTER_FREE_FALLBACKS", "b/model:free,paid/model,c/model:free")
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://local/v1")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "qwen2.5:7b")
    monkeypatch.setenv("OPENROUTER_LOCAL_FALLBACK", "true")
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setenv("NVIDIA_FALLBACKS", "nim:b/nim-model,c/not-nim")
    monkeypatch.setenv("OPENROUTER_MODEL", "a/model:free")
    monkeypatch.setattr(gw, "STATE", gw.GatewayState())
    monkeypatch.setattr(gw.model_profiles, "SETTINGS", str(tmp_path / "settings.json"))  # never the real toggle
    monkeypatch.delenv("MODEL_PROFILE", raising=False)
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        calls.append({"url": url, "model": json["model"], "auth": (headers or {}).get("Authorization")})
        bodies.append(json)
        reply = replies.pop(0) if replies else FakeResponse(200, OK)
        if isinstance(reply, Exception):
            raise reply
        return reply

    replies, bodies = [], []
    monkeypatch.setattr(gw.requests, "post", fake_post)
    app = Flask(__name__)
    app.register_blueprint(gw.create_llm_gateway_blueprint(), url_prefix="/llm")
    c = app.test_client()
    c.calls, c.replies, c.bodies = calls, replies, bodies
    return c


def ask(client, model):
    return client.post("/llm/v1/chat/completions", json={"model": model, "messages": [{"role": "user", "content": "hi"}]})


def test_free_models_go_to_openrouter_with_the_key(client):
    assert ask(client, "a/model:free").status_code == 200
    assert client.calls == [{"url": "https://openrouter.ai/api/v1/chat/completions", "model": "a/model:free",
                             "auth": "Bearer sk-or-test"}]


def test_non_free_names_never_reach_openrouter(client):
    assert ask(client, "qwen2.5:7b").status_code == 200
    assert ask(client, "openai/gpt-4o").status_code == 200
    assert all(c["url"].startswith("http://local/v1") for c in client.calls)
    assert all(c["auth"] == "Bearer local" for c in client.calls)


def test_busy_model_rotates_to_the_next_free_one_and_skips_paid(client):
    client.replies += [FakeResponse(429, BUSY), FakeResponse(429, BUSY), FakeResponse(200, OK)]
    assert ask(client, "a/model:free").status_code == 200
    assert [c["model"] for c in client.calls] == ["a/model:free", "b/model:free", "c/model:free"]
    assert "paid/model" not in [c["model"] for c in client.calls]


def test_daily_quota_switches_to_local_until_midnight(client):
    client.replies += [FakeResponse(429, DAILY)]
    assert ask(client, "a/model:free").status_code == 200
    assert client.calls[-1] == {"url": "http://local/v1/chat/completions", "model": "qwen2.5:7b", "auth": "Bearer local"}
    assert gw.STATE.quota_exhausted()
    ask(client, "a/model:free")  # later calls skip OpenRouter entirely
    assert client.calls[-1]["url"].startswith("http://local/v1")
    assert sum(c["url"].startswith("https://openrouter.ai") for c in client.calls) == 1


def test_quota_without_fallback_returns_429(client, monkeypatch):
    monkeypatch.setenv("OPENROUTER_LOCAL_FALLBACK", "false")
    gw.STATE.mark_exhausted()
    assert ask(client, "a/model:free").status_code == 429
    assert client.calls == []


def test_next_reset_is_utc_midnight():
    from datetime import datetime, timezone
    reset = gw.next_utc_midnight(datetime(2026, 10, 25, 13, 5, tzinfo=timezone.utc))
    assert reset == datetime(2026, 10, 26, tzinfo=timezone.utc)


def test_reasoning_is_off_for_openrouter_and_not_sent_locally(client):
    client.replies += [FakeResponse(429, DAILY)]
    ask(client, "a/model:free")
    assert client.bodies[0]["reasoning"] == {"enabled": False}
    assert "reasoning" not in client.bodies[1]  # the local fallback never sees the OpenRouter field


NIM_URL = "https://integrate.api.nvidia.com/v1/chat/completions"


def test_nim_models_go_to_nvidia_with_thinking_off(client):
    assert ask(client, "nim:a/nim-model").status_code == 200
    assert client.calls == [{"url": NIM_URL, "model": "a/nim-model", "auth": "Bearer nvapi-test"}]
    assert client.bodies[0]["chat_template_kwargs"] == {"thinking": False}
    assert "reasoning" not in client.bodies[0]


def test_nvidia_rotates_then_hands_over_to_openrouter_then_local(client):
    client.replies += [FakeResponse(429, {"status": 429, "detail": "Too many requests"}),
                       gw.requests.ReadTimeout("stalled"),
                       FakeResponse(429, DAILY)]
    assert ask(client, "nim:a/nim-model").status_code == 200
    urls_models = [(c["url"], c["model"]) for c in client.calls]
    assert urls_models == [(NIM_URL, "a/nim-model"), (NIM_URL, "b/nim-model"),
                           ("https://openrouter.ai/api/v1/chat/completions", "a/model:free"),
                           ("http://local/v1/chat/completions", "qwen2.5:7b")]
    assert "c/not-nim" not in [c["model"] for c in client.calls]  # only nim: names reach NVIDIA
    assert "chat_template_kwargs" not in client.bodies[2] and client.bodies[2]["reasoning"] == {"enabled": False}
    assert "chat_template_kwargs" not in client.bodies[3] and "reasoning" not in client.bodies[3]
    assert gw.STATE.is_cooling("nim:a/nim-model") and gw.STATE.is_cooling("nim:b/nim-model")


def test_retired_nvidia_model_is_skipped_for_the_day(client):
    client.replies += [FakeResponse(410, {"status": 410, "title": "Gone"})]
    ask(client, "nim:a/nim-model")
    assert gw.STATE.cooling["nim:a/nim-model"] - gw.time.monotonic() > 80000


def test_without_nvidia_key_nim_models_use_openrouter(client, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    ask(client, "nim:a/nim-model")
    assert client.calls[0]["url"].startswith("https://openrouter.ai")


def test_usage_is_logged_per_call_with_its_caller(client, monkeypatch, tmp_path):
    from app.utils import llm_usage
    monkeypatch.setenv("LLM_USAGE_LOG", str(tmp_path / "usage.jsonl"))
    answer = {"choices": [{"message": {"content": "ok"}}],
              "usage": {"prompt_tokens": 1200, "completion_tokens": 80, "completion_tokens_details": {"reasoning_tokens": 0}}}
    client.replies += [FakeResponse(200, answer), FakeResponse(200, answer)]
    client.post("/llm/v1/chat/completions", json={"model": "nim:a/nim-model", "messages": [{"role": "user", "content": "post"}],
                                                   "tools": [{"type": "function", "function": {"name": "create_post"}}]})
    client.post("/llm/v1/chat/completions", json={"model": "a/model:free", "messages": [
        {"role": "user", "content": "Respond with a JSON object in the following format: {...}"}],
        "response_format": {"type": "json_object"}})
    usage = client.get("/llm/usage").get_json()
    assert usage["calls"] == 2 and usage["prompt"] == 2400 and usage["total"] == 2560
    assert set(usage["by_kind"]) == {"agents", "knowledge_graph"}
    assert set(usage["by_provider"]) == {"nvidia", "openrouter"}
    assert llm_usage.caller_kind({"messages": [], "response_format": {"type": "json_schema", "json_schema": {"name": "annotations"}}}) == "annotator"


def test_usage_windows_select_by_time(monkeypatch, tmp_path):
    import json as _json
    from app.utils import llm_usage
    path = tmp_path / "usage.jsonl"
    monkeypatch.setenv("LLM_USAGE_LOG", str(path))
    rows = [{"t": "2026-10-25T01:00:00", "provider": "nvidia", "model": "m", "kind": "agents", "prompt": 10, "completion": 1},
            {"t": "2026-10-25T02:00:00", "provider": "nvidia", "model": "m", "kind": "agents", "prompt": 100, "completion": 5}]
    path.write_text("\n".join(_json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    assert llm_usage.summarize("2026-10-25T01:30:00")["total"] == 105
    assert llm_usage.summarize(None, "2026-10-25T01:30:00")["total"] == 11


def test_run_totals_skip_runs_from_before_logging_and_close_after_completion(monkeypatch, tmp_path):
    import json as _json
    from app.services.simulation_runner import SimulationRunner
    path = tmp_path / "usage.jsonl"
    monkeypatch.setenv("LLM_USAGE_LOG", str(path))
    rows = [{"t": "2026-10-25T02:58:00", "event": "logging_started"},
            {"t": "2026-10-25T03:00:00", "provider": "nvidia", "model": "m", "kind": "agents", "prompt": 1000, "completion": 50},
            {"t": "2026-10-25T03:10:00", "provider": "nvidia", "model": "m", "kind": "knowledge_graph", "prompt": 500, "completion": 20},
            {"t": "2026-10-25T05:00:00", "provider": "nvidia", "model": "m", "kind": "agents", "prompt": 9, "completion": 1}]
    path.write_text("\n".join(_json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    runs = [{"id": "current", "kind": "current", "started_at": "2026-10-25T02:59:00", "completed_at": "2026-10-25T03:20:00"},
            {"id": "old", "kind": "archived", "started_at": "2026-10-25T01:31:00"}]
    SimulationRunner._attach_token_usage(runs)
    assert "tokens" not in runs[1]  # started before logging began: no partial total
    assert runs[0]["tokens"]["total"] == 1570  # the 05:00 call is after the run's window closed
    assert runs[0]["tokens"]["by_kind"] == {"agents": 1050, "knowledge_graph": 520}


def test_better_profile_sends_each_role_to_the_responses_model(client, monkeypatch):
    monkeypatch.setenv("BETTER_BASE_URL", "http://better/v1")
    monkeypatch.setenv("BETTER_API_KEY", "k")
    gw.model_profiles.set_active("better")
    sent = []

    def fake_stream(body, timeout=240):
        sent.append(body)
        return {"id": "r1", "status": "completed", "text": "hello", "items": [], "citations": [],
                "usage": {"input_tokens": 10, "output_tokens": 3, "total_tokens": 13}}

    monkeypatch.setattr(gw.responses_client, "stream_responses", fake_stream)
    r = client.post("/llm/v1/chat/completions", headers={"X-GoT-Role": "orchestrator"},
                    json={"model": "nim:a/nim-model", "messages": [{"role": "system", "content": "be brief"},
                                                                  {"role": "user", "content": "hi"}]})
    assert r.status_code == 200 and r.get_json()["choices"][0]["message"]["content"] == "hello"
    assert sent[0]["model"] == "gpt-5.6-luna" and sent[0]["reasoning"] == {"effort": "high"}
    assert sent[0]["instructions"] == "be brief"
    assert client.calls == []  # NVIDIA was not asked
    ask(client, "nim:a/nim-model")  # no role header, plain text: low effort
    assert sent[1]["reasoning"] == {"effort": "low"}


def test_better_failure_falls_back_to_the_requested_nvidia_model(client, monkeypatch):
    monkeypatch.setenv("BETTER_BASE_URL", "http://better/v1")
    monkeypatch.setenv("BETTER_API_KEY", "k")
    gw.model_profiles.set_active("better")

    def down(body, timeout=240):
        raise gw.responses_client.ResponsesError("overloaded", 503)

    monkeypatch.setattr(gw.responses_client, "stream_responses", down)
    assert ask(client, "nim:a/nim-model").status_code == 200
    assert client.calls[0]["model"] == "a/nim-model"
    assert "better:gpt-5.6-luna" in gw.STATE.cooling


def test_nvidia_profile_keeps_each_callers_model(client):
    ask(client, "nim:c/annotator-model")
    assert client.calls[0]["model"] == "c/annotator-model"


def test_a_rejected_request_does_not_bench_the_better_model(client, monkeypatch):
    monkeypatch.setenv("BETTER_BASE_URL", "http://better/v1")
    monkeypatch.setenv("BETTER_API_KEY", "k")
    gw.model_profiles.set_active("better")

    def rejected(body, timeout=240):
        raise gw.responses_client.ResponsesError("bad request", 400)

    monkeypatch.setattr(gw.responses_client, "stream_responses", rejected)
    assert ask(client, "nim:a/nim-model").status_code == 200  # answered by NVIDIA
    assert "better:gpt-5.6-luna" not in gw.STATE.cooling


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


def test_gemini_models_go_to_google_with_thinking_off(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    assert ask(client, "gemini:gemini-3.1-flash-lite").status_code == 200
    assert client.calls[0] == {"url": GEMINI_URL, "model": "gemini-3.1-flash-lite", "auth": "Bearer g-key"}
    assert client.bodies[0]["reasoning_effort"] == "none"
    assert "chat_template_kwargs" not in client.bodies[0]


def test_gemini_outage_falls_back_to_nvidia(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "nim:a/nim-model")
    client.replies += [FakeResponse(503, {"error": {"message": "overloaded"}})]
    assert ask(client, "gemini:gemini-3.1-flash-lite").status_code == 200
    assert [c["url"] for c in client.calls] == [GEMINI_URL, NIM_URL]
    assert "gemini:gemini-3.1-flash-lite" in gw.STATE.cooling


def test_gemini_rejected_request_is_not_benched(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "nim:a/nim-model")
    client.replies += [FakeResponse(400, {"error": {"message": "bad field"}})]
    ask(client, "gemini:gemini-3.1-flash-lite")
    assert "gemini:gemini-3.1-flash-lite" not in gw.STATE.cooling
