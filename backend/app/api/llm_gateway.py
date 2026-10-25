"""OpenAI-compatible gateway for every model call: NVIDIA, OpenRouter free models, then local.

Point LLM_BASE_URL at http://127.0.0.1:5001/llm/v1. The report agent, the config and
profile generators, the OASIS agents (through camel), the annotator and Graphiti all
speak the OpenAI API, so none of them needs to know which provider answers.

Routing, by the model name a client asks for:
- 'nim:<model>' goes to NVIDIA's API (NVIDIA_API_KEY). If that model is busy, slow or
  unavailable, the next one in NVIDIA_FALLBACKS is tried, then OpenRouter
  (OPENROUTER_MODEL), then the local model.
- a name ending in ':free' goes to OpenRouter. Nothing else is ever sent there, so that
  key can only use free models. Busy free models rotate through OPENROUTER_FREE_FALLBACKS;
  when the key's daily free quota is used up, calls go to the local model until 00:00 UTC.
- any other model name goes straight to the local server (LOCAL_LLM_BASE_URL).

OPENROUTER_LOCAL_FALLBACK=false makes a call fail instead of falling back to the local
model. Hidden reasoning is turned off on both providers unless OPENROUTER_REASONING=on or
NVIDIA_REASONING=on: reasoning models otherwise spend the caller's max_tokens on it.

GET /llm/status shows quotas and what was routed where.
"""

import os
import threading
import time
from collections import Counter, deque
from datetime import datetime, timedelta, timezone

import requests
from flask import Blueprint, Response, jsonify, request

from ..utils import llm_usage, model_profiles, responses_client
from ..utils.logger import get_logger

logger = get_logger("mirofish.llm_gateway")
STARTED_AT = datetime.now().isoformat(timespec="seconds")

OPENROUTER_URL = "https://openrouter.ai/api/v1"
NVIDIA_URL = "https://integrate.api.nvidia.com/v1"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_PREFIX = "gemini:"
FREE_SUFFIX = ":free"
NIM_PREFIX = "nim:"
# Free OpenRouter models allow about 20 requests a minute; NVIDIA's free tier about 40
PER_MINUTE = {"openrouter": 18, "nvidia": 35, "better": 60, "gemini": int(os.environ.get("GEMINI_RPM", "120"))}
BETTER_PREFIX = "better:"


def _list(name: str) -> list[str]:
    return [m.strip() for m in os.environ.get(name, "").split(",") if m.strip()]


def settings() -> dict:
    return {
        "key": os.environ.get("OPENROUTER_API_KEY") or "",
        "fallbacks": _list("OPENROUTER_FREE_FALLBACKS"),
        "openrouter_model": os.environ.get("OPENROUTER_MODEL", ""),
        "nvidia_key": os.environ.get("NVIDIA_API_KEY") or "",
        "gemini_key": os.environ.get("GEMINI_API_KEY") or "",
        "gemini_fallback": os.environ.get("GEMINI_FALLBACK_MODEL", "nim:nvidia/nemotron-3.5-super-vl-120b-a12b"),
        "gemini_timeout": float(os.environ.get("GEMINI_TIMEOUT_SECONDS", "90")),
        "nvidia_fallbacks": _list("NVIDIA_FALLBACKS"),
        "nvidia_timeout": float(os.environ.get("NVIDIA_TIMEOUT_SECONDS", "90")),
        "nvidia_reasoning": os.environ.get("NVIDIA_REASONING", "off").lower() == "on",
        "local_url": os.environ.get("LOCAL_LLM_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/"),
        "local_model": os.environ.get("LOCAL_LLM_MODEL", "qwen2.5:7b"),
        "local_fallback": os.environ.get("OPENROUTER_LOCAL_FALLBACK", "true").lower() == "true",
        "timeout": float(os.environ.get("OPENROUTER_TIMEOUT_SECONDS", "180")),
        "reasoning": os.environ.get("OPENROUTER_REASONING", "off").lower() == "on",
    }


def is_free(model: str) -> bool:
    return isinstance(model, str) and model.endswith(FREE_SUFFIX)


def is_better(model: str) -> bool:
    return isinstance(model, str) and model.startswith(BETTER_PREFIX)


def is_nim(model: str) -> bool:
    return isinstance(model, str) and model.startswith(NIM_PREFIX)


def is_gemini(model: str) -> bool:
    return isinstance(model, str) and model.startswith(GEMINI_PREFIX)


def next_utc_midnight(now=None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


class GatewayState:
    def __init__(self):
        self.lock = threading.Lock()
        self.counts = Counter()
        self.by_model = Counter()
        self.cooling = {}  # model -> monotonic time it may be retried
        self.exhausted_until = None  # OpenRouter daily free quota, UTC datetime
        self.recent = {name: deque() for name in PER_MINUTE}  # call times, per provider
        self.last_error = None

    def quota_exhausted(self) -> bool:
        with self.lock:
            if self.exhausted_until and datetime.now(timezone.utc) >= self.exhausted_until:
                self.exhausted_until = None
            return self.exhausted_until is not None

    def mark_exhausted(self):
        with self.lock:
            self.exhausted_until = next_utc_midnight()

    def cool(self, model: str, seconds: float):
        with self.lock:
            self.cooling[model] = time.monotonic() + seconds

    def is_cooling(self, model: str) -> bool:
        with self.lock:
            return self.cooling.get(model, 0) > time.monotonic()

    def wait_for_slot(self, provider: str = "openrouter", max_wait: float = 60.0) -> bool:
        """Keep under a provider's per-minute limit; False if no slot frees up in time."""
        limit = PER_MINUTE[provider]
        deadline = time.monotonic() + max_wait
        while True:
            with self.lock:
                now = time.monotonic()
                recent = self.recent[provider]
                while recent and now - recent[0] > 60:
                    recent.popleft()
                if len(recent) < limit:
                    recent.append(now)
                    return True
                wait = 60 - (now - recent[0]) + 0.05
            if time.monotonic() + wait > deadline:
                return False
            time.sleep(min(wait, 2.0))

    def note(self, key: str, model: str = None):
        with self.lock:
            self.counts[key] += 1
            if model:
                self.by_model[model] += 1


STATE = GatewayState()


def _daily_quota_error(body: dict) -> bool:
    text = str((body or {}).get("error", {})).lower()
    return "per-day" in text or "per day" in text or "free-models-per-day" in text


def _error_json(resp):
    try:
        data = resp.json()
    except ValueError:
        return {"error": {"message": resp.text[:300], "code": resp.status_code}}
    return data if isinstance(data, dict) else {"error": {"message": str(data)[:300], "code": resp.status_code}}


def _passthrough(resp, stream: bool):
    if stream:
        return Response(resp.iter_content(chunk_size=None), status=resp.status_code,
                        content_type=resp.headers.get("Content-Type", "text/event-stream"))
    return Response(resp.content, status=resp.status_code,
                    content_type=resp.headers.get("Content-Type", "application/json"))


def _record(provider: str, model: str, kind: str, data) -> None:
    """Log the provider's token counts for one answered call; never fails the call."""
    try:
        llm_usage.record(provider, model, kind, data)
    except Exception as exc:  # disk full, bad usage block: the answer still goes back
        logger.warning(f"Could not log token usage: {exc}")


def _post_local(path: str, body: dict, cfg: dict, stream: bool = False, kind: str | None = None):
    resp = requests.post(f"{cfg['local_url']}{path}", json=body, headers={"Authorization": "Bearer local"},
                         timeout=cfg["timeout"], stream=stream)
    if not stream and path == "/chat/completions" and resp.status_code == 200:
        try:
            _record("local", body.get("model", ""), kind or llm_usage.caller_kind(body), resp.json())
        except ValueError:
            pass
    return _passthrough(resp, stream)


def _without(body: dict, *keys) -> dict:
    return {k: v for k, v in body.items() if k not in keys}


def _try_gemini(body: dict, model: str, cfg: dict, stream: bool, kind: str = "text"):
    """One call to Gemini's OpenAI-compatible API; None when it did not answer."""
    if STATE.is_cooling(model) or not STATE.wait_for_slot("gemini"):
        return None
    sent = _without(body, "reasoning", "chat_template_kwargs")  # other providers' fields
    sent.setdefault("reasoning_effort", "none")  # thinking off, like the other providers
    try:
        resp = requests.post(f"{GEMINI_URL}/chat/completions", json=dict(sent, model=model[len(GEMINI_PREFIX):]),
                             headers={"Authorization": f"Bearer {cfg['gemini_key']}"},
                             timeout=cfg["gemini_timeout"], stream=stream)
    except requests.RequestException as exc:
        STATE.last_error = {"model": model, "status": None, "error": exc.__class__.__name__}
        STATE.cool(model, 120)
        STATE.note("gemini_retry")
        return None
    if resp.status_code == 200 and stream:
        STATE.note("gemini", model)
        return _passthrough(resp, True)
    data = _error_json(resp)
    if resp.status_code == 200 and data.get("choices"):
        STATE.note("gemini", model)
        _record("gemini", model, kind, data)
        return Response(resp.content, status=200, content_type="application/json")
    STATE.last_error = {"model": model, "status": resp.status_code, "error": data.get("error")}
    # A rejected request says nothing about the model; quota and outages rest it
    if resp.status_code not in (400, 422):
        STATE.cool(model, 60 if resp.status_code == 429 else 300)
    STATE.note("gemini_retry")
    return None


def _try_nvidia(body: dict, candidates: list[str], cfg: dict, stream: bool, kind: str = "text"):
    """First NVIDIA model that answers, as a Flask response; None if none did."""
    sent = _without(body, "reasoning")  # OpenRouter-only field
    if "chat_template_kwargs" not in sent and not cfg["nvidia_reasoning"]:
        sent["chat_template_kwargs"] = {"thinking": False}
    headers = {"Authorization": f"Bearer {cfg['nvidia_key']}"}
    for candidate in candidates:
        if not is_nim(candidate) or STATE.is_cooling(candidate):
            continue
        if not STATE.wait_for_slot("nvidia"):
            break
        name = candidate[len(NIM_PREFIX):]
        try:
            resp = requests.post(f"{NVIDIA_URL}/chat/completions", json=dict(sent, model=name), headers=headers,
                                 timeout=cfg["nvidia_timeout"], stream=stream)
        except requests.RequestException as exc:
            # Busy free endpoints can sit on a request without answering: rest this model
            STATE.last_error = {"model": candidate, "status": None, "error": exc.__class__.__name__}
            STATE.cool(candidate, 300)
            STATE.note("nvidia_retry")
            continue
        if resp.status_code == 200 and stream:
            STATE.note("nvidia", candidate)
            return _passthrough(resp, True)
        data = _error_json(resp)
        if resp.status_code == 200 and data.get("choices"):
            STATE.note("nvidia", candidate)
            _record("nvidia", candidate, kind, data)
            return Response(resp.content, status=200, content_type="application/json")
        STATE.last_error = {"model": candidate, "status": resp.status_code,
                            "error": data.get("detail") or data.get("error") or data.get("title")}
        # Retired or not provisioned for this key: skip it today. Rate-limited: rest a minute.
        STATE.cool(candidate, 86400 if resp.status_code in (404, 410) else 60 if resp.status_code == 429 else 300)
        STATE.note("nvidia_retry")
    return None


def _try_better(body: dict, model: str, effort, kind: str):
    """One call to the Responses endpoint, translated both ways; None when it did not answer."""
    if STATE.is_cooling(model) or not STATE.wait_for_slot("better"):
        return None
    effort = effort or "low"
    try:
        request_body = responses_client.chat_to_responses(body, model[len(BETTER_PREFIX):], effort)
        result = responses_client.stream_responses(request_body)
    except responses_client.ResponsesError as exc:
        STATE.last_error = {"model": model, "status": exc.status, "error": str(exc)[:200]}
        if exc.status != 400:  # a rejected request says nothing about the model's health
            STATE.cool(model, 60 if exc.status == 429 else 120)
        STATE.note("better_retry")
        return None
    except (requests.RequestException, OSError, ValueError, KeyError) as exc:
        STATE.last_error = {"model": model, "status": None, "error": exc.__class__.__name__}
        STATE.cool(model, 120)
        STATE.note("better_retry")
        return None
    chat = responses_client.responses_to_chat(result, model)
    STATE.note("better", f"{model}@{effort}")
    _record("better", f"{model}@{effort}", kind, chat)
    return jsonify(chat)


def route_chat(body: dict, role: str | None = None):
    """Pick the provider for one chat completion and return a Flask response."""
    cfg = settings()
    model = body.get("model", "")
    stream = bool(body.get("stream"))
    kind = llm_usage.caller_kind(body, role)
    effort = None
    requested = model
    # Under the better profile, remote model names are placeholders: the role picks model and effort
    if is_better(model) or ((is_nim(model) or is_gemini(model)) and model_profiles.active() == "better"):
        model, effort = model_profiles.target(kind, "better")
        body = dict(body, model=model)

    def local(reason):
        routed = is_free(model) or is_nim(model) or is_better(model) or is_gemini(model)
        STATE.note(f"local:{reason}", cfg["local_model"] if routed else model)
        sent = _without(body, "reasoning", "chat_template_kwargs")
        if routed:
            sent["model"] = cfg["local_model"]
        return _post_local("/chat/completions", sent, cfg, stream, kind=kind)

    if is_better(model):
        if responses_client.configured() and not stream:
            answered = _try_better(body, model, effort, kind)
            if answered is not None:
                return answered
        # The better model did not answer: the model this caller asked for, else the role's default
        model = requested if (is_nim(requested) or is_gemini(requested)) else model_profiles.target(kind, "gemini")[0]
        body = dict(body, model=model)

    if is_gemini(model):
        if cfg["gemini_key"]:
            answered = _try_gemini(body, model, cfg, stream, kind=kind)
            if answered is not None:
                return answered
        model = cfg["gemini_fallback"]  # Gemini did not answer: NVIDIA, then OpenRouter, then local
        body = dict(body, model=model)

    if is_nim(model):
        if cfg["nvidia_key"]:
            answered = _try_nvidia(body, [model] + [m for m in cfg["nvidia_fallbacks"] if m != model], cfg, stream,
                                   kind=kind)
            if answered is not None:
                return answered
        if not is_free(cfg["openrouter_model"]):
            return local("nvidia_unavailable")
        model = cfg["openrouter_model"]  # NVIDIA did not answer: try OpenRouter's free models next

    if not is_free(model):
        return local("requested")
    if not cfg["key"]:
        return local("no_key")
    if STATE.quota_exhausted():
        if cfg["local_fallback"]:
            return local("quota")
        return jsonify({"error": {"message": "OpenRouter free-model quota used up for today", "code": 429}}), 429

    # Free models are often reasoning models; their hidden reasoning counts against the
    # caller's max_tokens and can leave an empty answer. Off unless asked for.
    sent = _without(body, "chat_template_kwargs")  # NVIDIA-only field
    if "reasoning" not in sent and not cfg["reasoning"]:
        sent["reasoning"] = {"enabled": False}
    candidates = [model] + [m for m in cfg["fallbacks"] if m != model]
    headers = {"Authorization": f"Bearer {cfg['key']}", "HTTP-Referer": "http://localhost:3000",
               "X-Title": "MiroFish GitOfThought"}
    last = None
    for candidate in candidates:
        if not is_free(candidate):  # the key must never reach a paid model
            logger.warning(f"Skipping non-free model in OPENROUTER_FREE_FALLBACKS: {candidate}")
            continue
        if STATE.is_cooling(candidate):
            continue
        if not STATE.wait_for_slot("openrouter"):
            break
        try:
            resp = requests.post(f"{OPENROUTER_URL}/chat/completions", json=dict(sent, model=candidate),
                                 headers=headers, timeout=cfg["timeout"], stream=stream)
        except requests.RequestException as exc:
            last = {"error": {"message": f"OpenRouter unreachable: {exc.__class__.__name__}", "code": 502}}
            STATE.cool(candidate, 30)
            continue
        if resp.status_code == 200 and stream:
            STATE.note("openrouter", candidate)
            return _passthrough(resp, True)
        data = _error_json(resp)
        if resp.status_code == 200 and data.get("choices"):
            STATE.note("openrouter", candidate)
            _record("openrouter", candidate, kind, data)
            if candidate != model:
                STATE.note("openrouter_substitute")
            return Response(resp.content, status=200, content_type="application/json")
        last = data
        STATE.last_error = {"model": candidate, "status": resp.status_code, "error": data.get("error")}
        if resp.status_code == 429 and _daily_quota_error(data):
            logger.warning("OpenRouter free-model daily quota used up; using the local model until 00:00 UTC")
            STATE.mark_exhausted()
            break
        # Upstream pool busy, provider down or model gone: try the next free model.
        # A model that cannot turn reasoning off would spend the caller's tokens on it: skip it today.
        mandatory_reasoning = resp.status_code == 400 and "reasoning is mandatory" in str(data.get("error", "")).lower()
        STATE.cool(candidate, 86400 if mandatory_reasoning else 60 if resp.status_code == 429 else 300)
        STATE.note("openrouter_retry")

    if cfg["local_fallback"]:
        return local("unavailable" if not STATE.quota_exhausted() else "quota")
    return jsonify(last or {"error": {"message": "No free model available", "code": 503}}), 503


def create_llm_gateway_blueprint() -> Blueprint:
    bp = Blueprint("llm_gateway", __name__)
    try:
        llm_usage.mark_started()  # runs that start after this get exact token totals
    except OSError as exc:
        logger.warning(f"Token usage log unavailable: {exc}")

    @bp.post("/v1/chat/completions")
    def chat_completions():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or not body.get("messages"):
            return jsonify({"error": {"message": "Send an OpenAI chat completion body", "code": 400}}), 400
        try:
            return route_chat(body, request.headers.get("X-GoT-Role"))
        except requests.RequestException as exc:
            logger.error(f"Model call failed: {exc}")
            return jsonify({"error": {"message": f"Model call failed: {exc.__class__.__name__}", "code": 502}}), 502

    @bp.post("/v1/embeddings")
    def embeddings():
        # Embeddings stay local (Ollama); the remote providers are only used for chat.
        cfg = settings()
        try:
            return _post_local("/embeddings", request.get_json(silent=True) or {}, cfg)
        except requests.RequestException as exc:
            return jsonify({"error": {"message": f"Local embeddings failed: {exc.__class__.__name__}", "code": 502}}), 502

    @bp.get("/v1/models")
    def models():
        cfg = settings()
        names = list(dict.fromkeys([os.environ.get("LLM_MODEL_NAME", "")] + cfg["nvidia_fallbacks"]
                                   + [cfg["openrouter_model"]] + cfg["fallbacks"] + [cfg["local_model"]]))
        return jsonify({"object": "list", "data": [{"id": n, "object": "model"} for n in names if n]})

    @bp.get("/usage")
    def usage():
        """Exact tokens over a window: ?since=<iso>&until=<iso> (local or UTC times; both optional)."""
        return jsonify(llm_usage.summarize(request.args.get("since"), request.args.get("until")))

    @bp.get("/status")
    def status():
        cfg = settings()
        quota = None
        if cfg["key"]:
            try:
                data = requests.get(f"{OPENROUTER_URL}/key", headers={"Authorization": f"Bearer {cfg['key']}"},
                                    timeout=10).json().get("data", {})
                quota = {"free_requests_today": data.get("free_model_daily_requests"),
                         "spend_usd": data.get("usage"), "free_tier": data.get("is_free_tier")}
            except (requests.RequestException, ValueError):
                quota = {"error": "OpenRouter unreachable"}
        with STATE.lock:
            return jsonify({
                "profile": model_profiles.active(),
                "routing": {"primary": os.environ.get("LLM_MODEL_NAME"), "gemini_key": bool(cfg["gemini_key"]),
                            "gemini_fallback": cfg["gemini_fallback"],
                            "nvidia_models": cfg["nvidia_fallbacks"], "nvidia_key": bool(cfg["nvidia_key"]),
                            "openrouter_models": [cfg["openrouter_model"]] + cfg["fallbacks"],
                            "local_model": cfg["local_model"], "local_fallback": cfg["local_fallback"]},
                "quota": quota,
                "quota_used_up_until": STATE.exhausted_until.isoformat() if STATE.exhausted_until else None,
                "counts": dict(STATE.counts), "by_model": dict(STATE.by_model),
                "tokens_since_start": {k: v for k, v in llm_usage.summarize(STARTED_AT).items()
                                       if k in ("since", "calls", "prompt", "completion", "total", "by_kind")},
                "cooling": [m for m, t in STATE.cooling.items() if t > time.monotonic()],
                "last_error": STATE.last_error,
            })

    return bp
