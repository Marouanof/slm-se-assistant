"""DevSLM inference gateway.

Speaks the frozen `/v1/*` contract (docs/contract.md) and forwards generation to
a real Ollama server. It adds the exact response shapes, the six contract error
codes, and `prompt_tokens/completion_tokens/latency_ms/ttft_ms` telemetry.

Model fine-tuning is out of scope; there are no job routes here.
"""

from __future__ import annotations

import json
import os
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

import guard
import routing
from errors import LLMError, fail_for
from ollama_client import chat_stream, list_tags

app = FastAPI(title="DevSLM inference-gateway", version="1.0.0")


@app.exception_handler(LLMError)
async def _llm_error_handler(_request: Request, exc: LLMError) -> JSONResponse:
    return _from_llm_error(exc)


def _error(code: str, message: str, status: int = 500, retry_after_ms: int | None = None) -> JSONResponse:
    return _from_llm_error(LLMError(code, message, status, retry_after_ms))


def _from_llm_error(exc: LLMError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content=exc.body())


def _error_frame(exc: LLMError) -> dict:
    return {"data": json.dumps(exc.body())}


# --------------------------------------------------------------------------------------
# /v1/chat/completions
# --------------------------------------------------------------------------------------

async def _frames(tag: str, messages: list[dict], options: dict, error_sink: dict | None = None):
    """Yield SSE frames for one generation: deltas, then one usage frame (§5.1).

    `error_sink`, when given, receives the raised `LLMError` so a non-streaming
    caller can still answer with the correct HTTP status (the emitted frame keeps
    the frozen `{"error":{code,message,retryAfterMs}}` shape).
    """
    started = time.perf_counter()
    first_token_ms: float | None = None
    prompt_tokens = 0
    completion_tokens = 0
    load_duration = 0
    prompt_eval_duration = 0
    total_duration = 0

    try:
        async for obj in chat_stream(tag, messages, options):
            content = (obj.get("message") or {}).get("content")
            if content:
                if first_token_ms is None:
                    first_token_ms = (time.perf_counter() - started) * 1000
                yield {"data": json.dumps({"choices": [{"delta": {"content": content}}]})}
            if obj.get("done"):
                prompt_tokens = obj.get("prompt_eval_count", prompt_tokens) or prompt_tokens
                completion_tokens = obj.get("eval_count", completion_tokens) or completion_tokens
                load_duration = obj.get("load_duration") or 0
                prompt_eval_duration = obj.get("prompt_eval_duration") or 0
                total_duration = obj.get("total_duration") or 0
    except LLMError as exc:
        # Headers are already flushed; surface the contract error as a data frame.
        if error_sink is not None:
            error_sink["exc"] = exc
        yield _error_frame(exc)
        return

    wall_ms = (time.perf_counter() - started) * 1000
    latency_ms = round(total_duration / 1e6) if total_duration else round(wall_ms)
    if load_duration or prompt_eval_duration:
        ttft_ms = round((load_duration + prompt_eval_duration) / 1e6)
    else:
        ttft_ms = round(first_token_ms or 0)
    yield {
        "data": json.dumps({
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "latency_ms": latency_ms,
                "ttft_ms": ttft_ms,
            }
        })
    }


async def _collect(tag: str, messages: list[dict], options: dict) -> tuple[str, dict, LLMError | None]:
    text_parts: list[str] = []
    usage: dict = {}
    sink: dict = {}
    async for frame in _frames(tag, messages, options, error_sink=sink):
        payload = json.loads(frame["data"])
        if "choices" in payload:
            text_parts.append(payload["choices"][0]["delta"]["content"])
        elif "usage" in payload:
            usage = payload["usage"]
    if "exc" in sink:
        return "", {}, sink["exc"]
    return "".join(text_parts), usage, None


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    # `?fail=<CODE>` hook — deterministic error injection for contract_test.py.
    fail = request.query_params.get("fail")
    if fail:
        exc = fail_for(fail)
        if exc is None:
            return _error("INTERNAL", f"unknown fail code {fail}", 400)
        return _from_llm_error(exc)

    # RAM floor is checked before the response starts so we can return a real 503.
    try:
        guard.check_ram()
    except LLMError as exc:
        return _from_llm_error(exc)

    body = await request.json()
    messages = body.get("messages", [])
    model = body.get("model", routing.DEFAULT_TAG)
    want_stream = body.get("stream", True)
    task = request.query_params.get("task") or request.headers.get("X-DevSLM-Task")
    tag = routing.resolve_tag(model, task, messages)
    options = routing.build_options(body.get("max_tokens"), body.get("temperature"))

    available = await list_tags()
    if available and tag not in available:
        return _error("MODEL_NOT_READY", f"model {tag} not loaded", 503)

    if not want_stream:
        text, usage, err = await _collect(tag, messages, options)
        if err is not None:
            return _from_llm_error(err)
        return {
            "id": f"chatcmpl-{int(time.time() * 1000)}",
            "object": "chat.completion",
            "model": tag,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}}],
            "usage": usage,
        }

    async def event_gen():
        async with guard.single_flight():  # one generation at a time (§5.8)
            async for frame in _frames(tag, messages, options):
                yield frame
        yield {"data": "[DONE]"}

    return EventSourceResponse(event_gen())


# --------------------------------------------------------------------------------------
# /v1/models, /v1/gpu/stats
# --------------------------------------------------------------------------------------

@app.get("/v1/models")
async def list_models():
    available = await list_tags()
    return {
        "models": [
            {
                "id": tag,
                "ready": tag in available,
                "quant": routing.TAG_QUANT.get(tag, "Q4_K_M"),
                "ctx": routing.NUM_CTX,
            }
            for tag in routing.KNOWN_TAGS
        ]
    }


@app.get("/v1/runtime")
async def runtime():
    """Live runtime profile: quantization, context window, decoding policy, guards.

    Reports the actual generation configuration (§1.3, §5.8) so the app can show
    what is really being served — greedy decoding, one-at-a-time generation and
    the free-RAM floor — rather than assuming it.
    """
    available = await list_tags()
    return {
        "models": list(routing.KNOWN_TAGS),
        "ready": [t for t in routing.KNOWN_TAGS if t in available],
        "defaultModel": routing.DEFAULT_TAG,
        "numCtx": routing.NUM_CTX,
        "maxPredict": routing.MAX_PREDICT,
        "numThread": routing.NUM_THREAD,
        "quantization": routing.TAG_QUANT.get(routing.DEFAULT_TAG, "Q4_K_M"),
        "decoding": "greedy (temp=0, top_k=1, seed=42)",
        "singleFlight": True,
        "ramGuard": True,
        "ramGuardGib": guard.RAM_GUARD_GIB,
    }


@app.get("/v1/gpu/stats")
async def gpu_stats():
    return guard.cpu_stats()


@app.get("/health")
async def health():
    return {"status": "ok", "service": "inference-gateway", "ram_free_gib": round(guard.free_ram_gib(), 2)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8001")))
