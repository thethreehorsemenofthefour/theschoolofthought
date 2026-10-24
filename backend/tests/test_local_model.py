"""Managed local inference setup never downloads or starts custom providers."""

import asyncio
import hashlib
import threading
from types import SimpleNamespace

import httpx
import pytest
from mirofish_audit import local_model


@pytest.fixture
def model_server(tmp_path, monkeypatch):
    binary = tmp_path / ".local/tools/llama.cpp/llama-b11856/llama-server"
    binary.parent.mkdir(parents=True)
    binary.write_text("native boundary")
    binary.chmod(0o700)
    weight = tmp_path / ".local/models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
    weight.parent.mkdir(parents=True)
    weight.write_bytes(b"test")
    state = SimpleNamespace(
        workspace=tmp_path,
        binary=binary,
        weight=weight,
        ready=False,
        owned=False,
        starts=[],
        requests=[],
        alias="local-qwen-1.5b-q4",
    )

    def handle(request):
        state.requests.append(str(request.url))
        assert request.url.host == "127.0.0.1" and request.url.port == 8081
        if not state.ready:
            raise httpx.ConnectError("not listening")
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": state.alias}]})
        raise AssertionError(request.url)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(local_model, "_http_client", lambda: client)
    monkeypatch.setattr(local_model, "_owned_server", lambda *_: state.owned)
    monkeypatch.setattr(local_model, "MODEL_SIZE", 4)
    monkeypatch.setattr(
        local_model, "MODEL_SHA256", hashlib.sha256(b"test").hexdigest()
    )
    monkeypatch.setattr(local_model, "POLL_SECONDS", 0.001)

    def start(args, **kwargs):
        state.starts.append((args, kwargs))
        state.ready = state.owned = True
        return SimpleNamespace(pid=12345, poll=lambda: None)

    monkeypatch.setattr(local_model.subprocess, "Popen", start)
    return state


def settings(url="http://127.0.0.1:8081/v1", provider="local"):
    return {"provider": provider, "llm_base_url": url}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "values",
    [
        settings(provider="gemini"),
        settings("http://127.0.0.1:11434/v1"),
        settings("http://localhost:8081/v1"),
    ],
)
async def test_custom_or_hosted_provider_is_untouched(model_server, values):
    assert await local_model.ensure_local_model(values, model_server.workspace) is None
    assert not model_server.starts and not model_server.requests


@pytest.mark.asyncio
async def test_starts_offline_detached_server_with_explicit_context(model_server):
    state = model_server
    result = await local_model.ensure_local_model(settings(), state.workspace)
    assert result["model"] == state.alias
    assert len(state.starts) == 1
    args, options = state.starts[0]
    assert str(state.binary) == args[0] and str(state.weight) in args
    assert args[args.index("--host") + 1] == "127.0.0.1"
    assert args[args.index("--parallel") + 1] == "4"
    assert args[args.index("--ctx-size") + 1] == "65536"
    assert "--no-context-shift" in args and "--offline" in args
    assert args[args.index("--reasoning") + 1] == "off"
    assert args[args.index("--cors-origins") + 1] == "localhost"
    assert "--no-cors-credentials" in args and "--no-ui" in args
    assert options["start_new_session"] is True
    assert options["env"]["LLAMA_CACHE"].startswith(str(state.workspace))
    assert (state.workspace / ".local/model/server.pid").read_text().strip() == "12345"


@pytest.mark.asyncio
async def test_reuses_ready_owned_server_without_starting(model_server):
    state = model_server
    state.ready = state.owned = True
    await local_model.ensure_local_model(settings(), state.workspace)
    assert not state.starts


@pytest.mark.asyncio
async def test_refuses_unmanaged_service_on_managed_port(model_server):
    model_server.ready = True
    with pytest.raises(RuntimeError, match="unmanaged"):
        await local_model.ensure_local_model(settings(), model_server.workspace)
    assert not model_server.starts


@pytest.mark.asyncio
async def test_refuses_wrong_model_alias(model_server):
    model_server.ready = model_server.owned = True
    model_server.alias = "different-model"
    with pytest.raises(RuntimeError, match="model"):
        await local_model.ensure_local_model(settings(), model_server.workspace)


@pytest.mark.asyncio
async def test_missing_assets_are_an_error_without_download(model_server):
    model_server.weight.unlink()
    with pytest.raises(RuntimeError, match="assets.*missing"):
        await local_model.ensure_local_model(settings(), model_server.workspace)
    assert not model_server.starts


@pytest.mark.asyncio
async def test_changed_weights_are_rejected_before_start(model_server):
    model_server.weight.write_bytes(b"oops")
    with pytest.raises(RuntimeError, match="checksum"):
        await local_model.ensure_local_model(settings(), model_server.workspace)
    assert not model_server.starts


@pytest.mark.asyncio
async def test_cancellation_does_not_start_model(model_server):
    stop = threading.Event()
    stop.set()
    with pytest.raises(asyncio.CancelledError):
        await local_model.ensure_local_model(settings(), model_server.workspace, stop)
    assert not model_server.starts
