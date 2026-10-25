"""Client for the "better models" endpoint: an OpenAI Responses API that only streams.

stream_responses() sends one request and assembles the streamed events into the text,
the output items (function calls, web searches), URL citations and the token usage. The
final response.completed event can arrive with an empty output list (web search does
this), so items are taken from response.output_item.done events as they arrive.

chat_to_responses() / responses_to_chat() translate between the chat-completions shape
MiroFish's callers use and the Responses shape, so the gateway can route any call here.
"""

from __future__ import annotations

import json
import os
import time
import uuid

import httpx

EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")


def configured() -> bool:
    return bool(os.environ.get("BETTER_BASE_URL") and os.environ.get("BETTER_API_KEY"))


def default_model() -> str:
    return os.environ.get("BETTER_MODEL", "gpt-5.6-luna")


class ResponsesError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def stream_responses(body: dict, timeout: float = 240.0) -> dict:
    """POST {BETTER_BASE_URL}/responses with stream=true; returns text, items, citations, usage, status."""
    url = os.environ["BETTER_BASE_URL"].rstrip("/") + "/responses"
    headers = {"Authorization": f"Bearer {os.environ['BETTER_API_KEY']}", "Content-Type": "application/json"}
    items, deltas, citations, final = [], [], [], None
    with httpx.stream("POST", url, json=dict(body, stream=True), headers=headers, timeout=timeout) as r:
        if r.status_code != 200:
            raise ResponsesError(r.read().decode("utf-8", "replace")[:400], r.status_code)
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            data = line[6:]
            if data == "[DONE]":
                break
            try:
                ev = json.loads(data)
            except ValueError:
                continue
            kind = ev.get("type")
            if kind == "response.output_item.done":
                items.append(ev.get("item") or {})
            elif kind == "response.output_text.delta":
                deltas.append(ev.get("delta") or "")
            elif kind == "response.output_text.annotation.added":
                citations.append(ev.get("annotation") or {})
            elif kind in ("response.completed", "response.incomplete", "response.failed"):
                final = ev.get("response") or {}
            elif kind == "error":
                err = ev.get("error") if isinstance(ev.get("error"), dict) else ev
                # A malformed request is this call's problem, not the model's: report it as a 400
                status = 400 if err.get("type") == "invalid_request_error" else None
                raise ResponsesError(str(err.get("message") or ev)[:400], status)
    final = final or {}
    if final.get("status") == "failed":
        raise ResponsesError(str(final.get("error") or "Response failed")[:400])
    if not items:
        items = final.get("output") or []
    text = "".join(c.get("text", "") for it in items if it.get("type") == "message"
                   for c in it.get("content") or [] if c.get("type") == "output_text") or "".join(deltas)
    for it in items:  # citations also live on the message parts
        for c in it.get("content") or []:
            for a in c.get("annotations") or []:
                if a not in citations:
                    citations.append(a)
    return {"id": final.get("id"), "status": final.get("status") or "completed", "text": text, "items": items,
            "citations": [a for a in citations if a.get("type") == "url_citation"], "usage": final.get("usage") or {}}


def _text_parts(content) -> list | str:
    if isinstance(content, str):
        return content
    parts = []
    for p in content or []:
        if p.get("type") == "text":
            parts.append({"type": "input_text", "text": p.get("text", "")})
        elif p.get("type") == "image_url":
            url = p.get("image_url", {}).get("url") if isinstance(p.get("image_url"), dict) else p.get("image_url")
            parts.append({"type": "input_image", "image_url": url})
    return parts


def chat_to_responses(body: dict, model: str, effort: str) -> dict:
    """A chat-completions request as a Responses request."""
    system, items = [], []
    for m in body.get("messages") or []:
        role = m.get("role")
        if role in ("system", "developer"):
            c = m.get("content")
            system.append(c if isinstance(c, str) else " ".join(p.get("text", "") for p in c or []))
        elif role == "tool":
            items.append({"type": "function_call_output", "call_id": m.get("tool_call_id") or "",
                          "output": m.get("content") if isinstance(m.get("content"), str) else json.dumps(m.get("content"))})
        elif role == "assistant":
            if m.get("content"):
                items.append({"role": "assistant", "content": m["content"] if isinstance(m["content"], str)
                              else " ".join(p.get("text", "") for p in m["content"])})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                items.append({"type": "function_call", "call_id": tc.get("id") or "", "name": fn.get("name", ""),
                              "arguments": fn.get("arguments") or "{}"})
        else:
            items.append({"role": "user", "content": _text_parts(m.get("content"))})
    out = {"model": model, "input": items, "reasoning": {"effort": effort if effort in EFFORTS else "low"}}
    if system:
        out["instructions"] = "\n\n".join(system)
    tools = [{"type": "function", "name": t["function"]["name"], "description": t["function"].get("description", ""),
              "parameters": t["function"].get("parameters") or {"type": "object", "properties": {}}}
             for t in body.get("tools") or [] if t.get("type") == "function" and t.get("function")]
    if tools:
        out["tools"] = tools
        choice = body.get("tool_choice")
        if isinstance(choice, dict) and (choice.get("function") or {}).get("name"):
            out["tool_choice"] = {"type": "function", "name": choice["function"]["name"]}
        elif choice in ("auto", "none", "required"):
            out["tool_choice"] = choice
    fmt = body.get("response_format") or {}
    if fmt.get("type") == "json_object":
        out["text"] = {"format": {"type": "json_object"}}
        # JSON mode needs the word "json" in the input itself; system prompts went to instructions
        if "json" not in json.dumps(items).lower():
            items.insert(0, {"role": "developer", "content": "Respond with a JSON object."})
    elif fmt.get("type") == "json_schema":
        js = fmt.get("json_schema") or {}
        out["text"] = {"format": {"type": "json_schema", "name": js.get("name") or "output",
                                  "schema": js.get("schema") or {}, "strict": bool(js.get("strict"))}}
    return out


def responses_to_chat(result: dict, model: str) -> dict:
    """An assembled Responses result as a chat-completions response."""
    calls = [{"id": it.get("call_id") or it.get("id") or f"call_{uuid.uuid4().hex[:12]}", "type": "function",
              "function": {"name": it.get("name", ""), "arguments": it.get("arguments") or "{}"}}
             for it in result["items"] if it.get("type") == "function_call"]
    message = {"role": "assistant", "content": result["text"] or None}
    if calls:
        message["tool_calls"] = calls
    u = result.get("usage") or {}
    finish = "tool_calls" if calls else ("length" if result.get("status") == "incomplete" else "stop")
    return {
        "id": result.get("id") or f"chatcmpl-{uuid.uuid4().hex}", "object": "chat.completion", "created": int(time.time()),
        "model": model, "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": u.get("input_tokens", 0), "completion_tokens": u.get("output_tokens", 0),
                  "total_tokens": u.get("total_tokens", 0),
                  "completion_tokens_details": {"reasoning_tokens": (u.get("output_tokens_details") or {}).get("reasoning_tokens", 0)},
                  "prompt_tokens_details": {"cached_tokens": (u.get("input_tokens_details") or {}).get("cached_tokens", 0)}},
    }


def web_search(query: str, effort: str = "low") -> dict:
    """Hosted web search: the model's answer plus the pages it cited."""
    result = stream_responses({
        "model": default_model(), "tools": [{"type": "web_search"}], "reasoning": {"effort": effort},
        "input": [{"role": "user", "content": (
            f"Search the web for recent, authoritative sources on: {query}\n"
            "Summarise the most decision-relevant facts (numbers, named players, dates, regulation) in a few "
            "sentences and cite every source you used.")}],
    })
    seen, pages = set(), []
    for c in result["citations"]:
        url = (c.get("url") or "").split("?utm_source=")[0]
        if url and url not in seen:
            seen.add(url)
            pages.append({"title": c.get("title") or url, "url": url, "snippet": ""})
    return {"text": result["text"], "pages": pages, "usage": result["usage"]}
