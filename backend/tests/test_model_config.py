from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from mirofish_audit import model_config


@pytest.mark.asyncio
async def test_automatic_models_use_provider_ids_and_share_one_key(monkeypatch):
    client = SimpleNamespace(
        models=SimpleNamespace(
            list=AsyncMock(
                return_value=SimpleNamespace(
                    data=[
                        SimpleNamespace(id="embedding-model"),
                        SimpleNamespace(id="models/gemini-fixture-flash"),
                        SimpleNamespace(id="gemini-fixture-pro"),
                    ]
                )
            )
        ),
        close=AsyncMock(),
    )
    monkeypatch.setattr(model_config, "create_model_client", lambda settings: client)
    original = {
        "provider": "gemini",
        "llm_api_key": "fixture-key",
        "orchestrator_model": "",
        "swarm_model": "",
    }
    resolved = await model_config.resolve_models(original)
    assert (
        resolved["orchestrator_model"]
        == resolved["swarm_model"]
        == "gemini-fixture-flash"
    )
    assert original["orchestrator_model"] == ""
    assert client.close.await_count == 1


@pytest.mark.asyncio
async def test_explicit_role_models_do_not_need_discovery(monkeypatch):
    discovery = AsyncMock(side_effect=AssertionError("Do not discover explicit models"))
    monkeypatch.setattr(model_config, "discover_models", discovery)
    settings = {
        "provider": "gemini",
        "llm_api_key": "fixture-key",
        "orchestrator_model": "planner",
        "swarm_model": "worker",
    }
    assert await model_config.resolve_models(settings) == settings


@pytest.mark.asyncio
async def test_partial_model_selection_preserves_selected_role(monkeypatch):
    monkeypatch.setattr(
        model_config,
        "discover_models",
        AsyncMock(return_value=[{"id": "available-chat"}]),
    )
    resolved = await model_config.resolve_models(
        {"provider": "local", "orchestrator_model": "chosen", "swarm_model": ""}
    )
    assert (
        resolved["orchestrator_model"] == "chosen"
        and resolved["swarm_model"] == "available-chat"
    )


@pytest.mark.asyncio
async def test_model_discovery_errors_never_expose_credentials(monkeypatch):
    client = SimpleNamespace(
        models=SimpleNamespace(
            list=AsyncMock(side_effect=httpx.ConnectError("fixture-secret"))
        ),
        close=AsyncMock(),
    )
    monkeypatch.setattr(model_config, "create_model_client", lambda settings: client)
    with pytest.raises(ValueError) as error:
        await model_config.discover_models({})
    assert "fixture-secret" not in str(error.value)
    assert client.close.await_count == 1


@pytest.mark.parametrize(
    "settings",
    [
        {"provider": "gemini"},
        {"provider": "local", "llm_base_url": "https://outside.example/v1"},
        {
            "provider": "openai-compatible",
            "llm_base_url": "https://name:secret@outside.example/v1",
        },
    ],
)
def test_provider_connection_rejects_missing_keys_and_unsafe_urls(settings):
    with pytest.raises(ValueError):
        model_config.provider_connection(settings)


def test_only_non_text_models_require_explicit_selection():
    with pytest.raises(ValueError, match="No text models"):
        model_config.automatic_model([{"id": "text-embedding-fixture"}], "gemini")


def test_automatic_gemini_selection_prefers_advertised_current_alias():
    assert (
        model_config.automatic_model(
            [
                {"id": "gemini-old-flash"},
                {"id": "gemini-flash-latest"},
            ],
            "gemini",
        )
        == "gemini-flash-latest"
    )
