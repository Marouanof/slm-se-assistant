"""SSE client for the inference gateway.

This is the single place the backend talks to `LLM_BASE_URL`. Agent nodes, the
chat proxy and the analyze pipeline all go through here so LLMOps tracing has one
choke point.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from config import settings


class LLMError(RuntimeError):
    """An error returned by the inference server, per the frozen contract.

    Carries the contract error `code` (e.g. MODEL_OVERLOADED) so callers can
    render a code-specific UI instead of a generic failure.
    """

    def __init__(self, code: str, message: str, status: int = 502,
                 retry_after_ms: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.retry_after_ms = retry_after_ms

    def as_error(self) -> dict:
        body: dict = {"code": self.code, "message": self.message}
        if self.retry_after_ms is not None:
            body["retryAfterMs"] = self.retry_after_ms
        return body


def _payload(messages: list[dict], model: str, temperature: float, max_tokens: int) -> dict:
    return {
        "model": model,
        "messages": messages,
        "stream": True,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }


def _error_from(status: int, body: bytes) -> LLMError:
    """Turn a non-2xx inference response into an LLMError carrying its code."""
    code, message, retry = "INTERNAL", f"inference error {status}", None
    try:
        error = json.loads(body).get("error", {})
        code = error.get("code", code)
        message = error.get("message", message)
        retry = error.get("retryAfterMs")
    except (ValueError, AttributeError):
        pass
    return LLMError(code, message, status, retry)


async def stream_chat(
    messages: list[dict],
    model: str = settings.default_model,
    temperature: float = 0.2,
    max_tokens: int = 2048,
    fail: str | None = None,
    task: str | None = None,
) -> AsyncIterator[tuple[str, Any]]:
    """Yield ("token", str) chunks then one ("usage", dict).

    When ``task`` is given, task→model routing applies: the routed tag is
    sent as ``model`` and the ``X-DevSLM-Task`` header lets the gateway apply
    its authoritative routing table regardless of the requested model.
    """
    headers: dict[str, str] = {}
    if task:
        from agents.routing import model_for_task

        routed = model_for_task(task)
        if routed:
            model = routed
        headers["X-DevSLM-Task"] = task
    url = f"{settings.llm_base_url}/v1/chat/completions"
    if fail:
        url = f"{url}?fail={fail}"
    timeout = httpx.Timeout(connect=5.0, read=None, write=30.0, pool=5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream(
            "POST", url, json=_payload(messages, model, temperature, max_tokens), headers=headers or None
        ) as resp:
            if resp.status_code >= 400:
                raise _error_from(resp.status_code, await resp.aread())
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[len("data:"):].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                if "usage" in chunk:
                    yield ("usage", chunk["usage"])
                elif "choices" in chunk:
                    delta = chunk["choices"][0].get("delta", {})
                    content = delta.get("content")
                    if content:
                        yield ("token", content)


async def complete(
    messages: list[dict],
    model: str = settings.default_model,
    temperature: float = 0.2,
    max_tokens: int = 2048,
    fail: str | None = None,
    task: str | None = None,
) -> dict:
    """Collect a streamed completion into {text, usage}."""
    text_parts: list[str] = []
    usage: dict = {}
    async for kind, value in stream_chat(messages, model, temperature, max_tokens, fail, task=task):
        if kind == "token":
            text_parts.append(value)
        elif kind == "usage":
            usage = value
    return {"text": "".join(text_parts), "usage": usage}
