"""Model profiles, the settings endpoint and the Responses translation."""

import json

import pytest
from flask import Flask

from app.api.settings import settings_bp
from app.utils import model_profiles, responses_client as rc


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(model_profiles, "SETTINGS", str(tmp_path / "settings.json"))
    monkeypatch.delenv("MODEL_PROFILE", raising=False)
    monkeypatch.setenv("LLM_MODEL_NAME", "nim:main/model")
    monkeypatch.setenv("ANNOTATOR_MODEL_NAME", "nim:small/model")
    monkeypatch.delenv("GRAPHITI_LLM_MODEL", raising=False)


@pytest.fixture
def api():
    app = Flask(__name__)
    app.register_blueprint(settings_bp, url_prefix="/api/settings")
    return app.test_client()


def test_default_profile_is_gemini_and_reports_each_parts_model():
    assert model_profiles.active() == "gemini"
    assert model_profiles.target("annotator") == ("nim:small/model", None)
    assert model_profiles.target("knowledge_graph") == ("nim:main/model", None)


def test_better_efforts_follow_the_role():
    efforts = {r: model_profiles.target(r, "better")[1] for r in model_profiles.ROLES}
    assert efforts["orchestrator"] == "high"
    assert efforts["structured"] == efforts["summarizer"] == "medium"
    assert efforts["agents"] == efforts["annotator"] == "low"


def test_settings_endpoint_switches_and_refuses_unconfigured(api, monkeypatch):
    monkeypatch.delenv("BETTER_BASE_URL", raising=False)
    monkeypatch.delenv("BETTER_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    data = api.get("/api/settings/models").get_json()["data"]
    assert data["active"] == "gemini"
    assert {p["id"]: p["available"] for p in data["profiles"]} == {"gemini": True, "better": False}
    assert api.post("/api/settings/models", json={"profile": "better"}).status_code == 400

    monkeypatch.setenv("BETTER_BASE_URL", "http://better/v1")
    monkeypatch.setenv("BETTER_API_KEY", "k")
    r = api.post("/api/settings/models", json={"profile": "better"})
    assert r.status_code == 200 and r.get_json()["data"]["active"] == "better"
    assert model_profiles.active() == "better"
    assert api.post("/api/settings/models", json={"profile": "nope"}).status_code == 400


def test_chat_request_becomes_a_responses_request():
    body = {
        "messages": [
            {"role": "system", "content": "You are Ada."},
            {"role": "user", "content": "Post something"},
            {"role": "assistant", "content": None,
             "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "create_post", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "c1", "content": "posted"},
        ],
        "tools": [{"type": "function", "function": {"name": "create_post", "description": "Post",
                                                    "parameters": {"type": "object", "properties": {}}}}],
        "tool_choice": "required",
        "response_format": {"type": "json_schema", "json_schema": {"name": "out", "schema": {"type": "object"}}},
    }
    out = rc.chat_to_responses(body, "gpt-5.6-luna", "medium")
    assert out["instructions"] == "You are Ada."
    assert out["reasoning"] == {"effort": "medium"}
    assert [i.get("type") or i["role"] for i in out["input"]] == ["user", "function_call", "function_call_output"]
    assert out["tools"][0]["name"] == "create_post" and out["tool_choice"] == "required"
    assert out["text"]["format"]["type"] == "json_schema" and out["text"]["format"]["name"] == "out"
    assert rc.chat_to_responses({"messages": []}, "m", "minimal")["reasoning"] == {"effort": "low"}


def test_responses_result_becomes_a_chat_completion():
    result = {"id": "r", "status": "completed", "text": "", "citations": [],
              "items": [{"type": "function_call", "call_id": "c9", "name": "like_post", "arguments": "{\"post_id\": 3}"}],
              "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                        "output_tokens_details": {"reasoning_tokens": 12}, "input_tokens_details": {"cached_tokens": 64}}}
    chat = rc.responses_to_chat(result, "better:gpt-5.6-luna")
    choice = chat["choices"][0]
    assert choice["finish_reason"] == "tool_calls"
    assert choice["message"]["tool_calls"][0]["function"] == {"name": "like_post", "arguments": "{\"post_id\": 3}"}
    assert chat["usage"]["prompt_tokens"] == 100 and chat["usage"]["completion_tokens_details"]["reasoning_tokens"] == 12
    assert chat["usage"]["prompt_tokens_details"]["cached_tokens"] == 64


class FakeStream:
    def __init__(self, events, status=200):
        self.status_code = status
        self.lines = [f"data: {json.dumps(e)}" for e in events] + ["data: [DONE]"]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_lines(self):
        return iter(self.lines)

    def read(self):
        return b"bad request"


def test_stream_is_assembled_from_output_items(monkeypatch):
    monkeypatch.setenv("BETTER_BASE_URL", "http://better/v1")
    monkeypatch.setenv("BETTER_API_KEY", "k")
    message = {"type": "message", "content": [{"type": "output_text", "text": "Rates rose.",
               "annotations": [{"type": "url_citation", "url": "https://boe.example/rates?utm_source=openai",
                                "title": "Rates"}]}]}
    events = [{"type": "response.output_text.delta", "delta": "Rates "},
              {"type": "response.output_item.done", "item": message},
              {"type": "response.completed", "response": {"id": "r1", "status": "completed", "output": [],
                                                          "usage": {"input_tokens": 5, "output_tokens": 2}}}]
    monkeypatch.setattr(rc.httpx, "stream", lambda *a, **k: FakeStream(events))
    result = rc.stream_responses({"model": "m", "input": []})
    assert result["text"] == "Rates rose." and result["usage"]["input_tokens"] == 5
    found = rc.web_search("bank rates")
    assert found["pages"] == [{"title": "Rates", "url": "https://boe.example/rates", "snippet": ""}]

    monkeypatch.setattr(rc.httpx, "stream", lambda *a, **k: FakeStream([], status=429))
    with pytest.raises(rc.ResponsesError) as err:
        rc.stream_responses({"model": "m", "input": []})
    assert err.value.status == 429


def test_json_mode_puts_the_word_json_in_the_input():
    body = {"messages": [{"role": "system", "content": "Return JSON only."}, {"role": "user", "content": "Plan it"}],
            "response_format": {"type": "json_object"}}
    out = rc.chat_to_responses(body, "m", "high")
    assert out["input"][0] == {"role": "developer", "content": "Respond with a JSON object."}
    body["messages"][1]["content"] = "Plan it, as JSON"
    assert rc.chat_to_responses(body, "m", "high")["input"][0]["role"] == "user"  # already there: nothing added


def test_request_errors_in_the_stream_are_400s(monkeypatch):
    monkeypatch.setenv("BETTER_BASE_URL", "http://better/v1")
    monkeypatch.setenv("BETTER_API_KEY", "k")
    events = [{"type": "error", "error": {"type": "invalid_request_error", "message": "needs json"}}]
    monkeypatch.setattr(rc.httpx, "stream", lambda *a, **k: FakeStream(events))
    with pytest.raises(rc.ResponsesError) as err:
        rc.stream_responses({"model": "m", "input": []})
    assert err.value.status == 400 and "needs json" in str(err.value)


def test_old_nvidia_setting_reads_as_gemini():
    model_profiles.set_active("better")
    import json
    with open(model_profiles.SETTINGS, "w", encoding="utf-8") as f:
        json.dump({"model_profile": "nvidia"}, f)
    assert model_profiles.active() == "gemini"
