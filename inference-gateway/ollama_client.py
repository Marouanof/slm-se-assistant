"""Thin async wrapper over the Ollama HTTP API.

Only the endpoints the gateway needs: `/api/chat` (streaming), `/api/tags`,
`/api/ps` and `/api/show`. Everything is translated into contract errors here so
callers never see raw Ollama payloads.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator

import httpx

from errors import map_ollama_error

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")
REQUEST_TIMEOUT_S = float(os.environ.get("REQUEST_TIMEOUT_S", "300"))


def _client() -> httpx.AsyncClient:
    # `read=None` — CPU generation can be slow to first token (matches the backend).
    timeout = httpx.Timeout(connect=5.0, read=None, write=30.0, pool=5.0)
    return httpx.AsyncClient(base_url=OLLAMA_BASE_URL, timeout=timeout)


async def list_tags() -> set[str]:
    """Names of locally available models; empty set when the server is unreachable."""
    try:
        async with _client() as client:
            resp = await client.get("/api/tags")
            if resp.status_code >= 400:
                return set()
            data = resp.json()
    except httpx.HTTPError:
        return set()
    return {m.get("name", "") for m in data.get("models", [])}


async def running_models() -> set[str]:
    try:
        async with _client() as client:
            resp = await client.get("/api/ps")
            if resp.status_code >= 400:
                return set()
            data = resp.json()
    except httpx.HTTPError:
        return set()
    return {m.get("name", "") for m in data.get("models", [])}


async def chat_stream(tag: str, messages: list[dict], options: dict,
                      keep_alive: str = "30m") -> AsyncIterator[dict]:
    """Stream `/api/chat` objects.

    Yields each decoded NDJSON object. The caller inspects `message.content` and the
    final `done:true` object (which carries the token/duration counters).
    """
    payload = {
        "model": tag,
        "messages": messages,
        "stream": True,
        "keep_alive": keep_alive,
        "options": options,
    }
    async with _client() as client:
        async with client.stream("POST", "/api/chat", json=payload) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode(errors="replace")
                raise map_ollama_error(resp.status_code, _extract_message(body))
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "error" in obj:
                    raise map_ollama_error(500, str(obj["error"]))
                yield obj


def _extract_message(body: str) -> str:
    try:
        return str(json.loads(body).get("error", body))
    except (ValueError, AttributeError):
        return body
