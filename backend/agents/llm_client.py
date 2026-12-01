"""SSE client for the (mock) inference server.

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


def _payload(messages: list[dict], model: str, temperature: float, max_tokens: int) -> dict:
    return {
        "model": model,
        "messages": messages,
        "stream": True,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }


async def stream_chat(
    messages: list[dict],
    model: str = "qwen-7b-lora",
    temperature: float = 0.2,
    max_tokens: int = 2048,
) -> AsyncIterator[tuple[str, Any]]:
    """Yield ("token", str) chunks then one ("usage", dict)."""
    url = f"{settings.llm_base_url}/v1/chat/completions"
    timeout = httpx.Timeout(connect=5.0, read=None, write=30.0, pool=5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("POST", url, json=_payload(messages, model, temperature, max_tokens)) as resp:
            resp.raise_for_status()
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
    model: str = "qwen-7b-lora",
    temperature: float = 0.2,
    max_tokens: int = 2048,
) -> dict:
    """Collect a streamed completion into {text, usage}."""
    text_parts: list[str] = []
    usage: dict = {}
    async for kind, value in stream_chat(messages, model, temperature, max_tokens):
        if kind == "token":
            text_parts.append(value)
        elif kind == "usage":
            usage = value
    return {"text": "".join(text_parts), "usage": usage}
