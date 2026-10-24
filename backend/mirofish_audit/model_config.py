"""Shared model connection and automatic model selection for local swarm runs."""

import ipaddress
from urllib.parse import urlparse

import httpx
from openai import AsyncOpenAI, OpenAIError

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
LOCAL_BASE_URL = "http://127.0.0.1:11434/v1"


def loopback_url(value):
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        return False
    if parsed.hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(parsed.hostname).is_loopback
    except ValueError:
        return False


def provider_connection(settings):
    provider = settings.get("provider", "gemini")
    if provider not in {"gemini", "openai-compatible", "local"}:
        raise ValueError("Choose Gemini, OpenAI-compatible, or local")
    base_url = settings.get("llm_base_url") or (
        LOCAL_BASE_URL if provider == "local" else GEMINI_BASE_URL
    )
    url = urlparse(base_url)
    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
    ):
        raise ValueError(
            "Model base URL must be HTTP(S), without embedded credentials or query parameters"
        )
    if provider == "gemini" and base_url.rstrip("/") != GEMINI_BASE_URL.rstrip("/"):
        raise ValueError(
            "Gemini uses its OpenAI-compatible endpoint; choose another provider for a custom URL"
        )
    if provider == "local" and not loopback_url(base_url):
        raise ValueError("Local models require a loopback endpoint")
    key = settings.get("llm_api_key", "")
    if not loopback_url(base_url) and not key:
        raise ValueError("Enter your provider API key in Settings")
    return base_url, key or "local"


def create_model_client(settings):
    endpoint, key = provider_connection(settings)
    return AsyncOpenAI(
        api_key=key,
        base_url=endpoint,
        timeout=60,
        max_retries=0,
        http_client=httpx.AsyncClient(trust_env=False),
    )


async def discover_models(settings):
    client = create_model_client(settings)
    try:
        page = await client.models.list()
        models = []
        for model in page.data:
            name = getattr(model, "id", None)
            if isinstance(name, str) and settings.get("provider", "gemini") == "gemini":
                name = name.removeprefix("models/")
            if isinstance(name, str) and name.strip() and name not in models:
                models.append(name)
        if not models:
            raise ValueError(
                "The provider returned no model IDs; enter your model IDs manually"
            )
        return [{"id": name} for name in models]
    except ValueError:
        raise
    except (OpenAIError, httpx.HTTPError) as exc:
        message = {
            401: "Provider authentication failed; check the API key",
            402: "Provider credits are depleted; add credits or use another API key",
            403: "Provider access was denied; check the API key and model access",
            429: "Provider quota or rate limit was reached",
        }.get(
            getattr(exc, "status_code", None),
            "Model discovery failed; enter model IDs manually or check the provider connection",
        )
        raise ValueError(message) from None
    finally:
        await client.close()


def automatic_model(models, provider):
    excluded = (
        "embed",
        "imagen",
        "image",
        "tts",
        "audio",
        "whisper",
        "rerank",
        "moderation",
        "veo",
        "realtime",
    )
    candidates = [
        model["id"]
        for model in models
        if not any(word in model["id"].lower() for word in excluded)
    ]
    if not candidates:
        raise ValueError("No text models were advertised; enter model IDs in Settings")
    if provider == "gemini":
        if "gemini-flash-latest" in candidates:
            return "gemini-flash-latest"
        stable_flash = [
            name
            for name in candidates
            if "flash" in name.lower()
            and not any(
                word in name.lower() for word in ("preview", "experimental", "-exp")
            )
        ]
        if stable_flash:
            return stable_flash[0]
    return candidates[0]


async def resolve_models(settings):
    resolved = dict(settings)
    provider_connection(resolved)
    missing = [
        role for role in ("orchestrator_model", "swarm_model") if not resolved.get(role)
    ]
    if missing:
        selected = automatic_model(
            await discover_models(resolved), resolved.get("provider", "gemini")
        )
        for role in missing:
            resolved[role] = selected
    return resolved
