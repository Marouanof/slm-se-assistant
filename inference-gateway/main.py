"""DevSLM inference gateway.

Speaks the frozen `/v1/*` contract (docs/contract.md) — the same surface as
`mock-llm` — but forwards generation to a real Ollama server. It adds the four
things Ollama does not provide: the exact `/v1/*` shapes, the six contract error
codes, `prompt_tokens/completion_tokens/latency_ms/ttft_ms` telemetry, and the
non-LLM routes (`/v1/jobs`, `/v1/jobs/:id/loss`, `/v1/gpu/stats`, static JSON).

See docs/implementation.md §5. The backend is the only caller; point
`LLM_BASE_URL` at this service to run the app on the real models.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

import guard
import routing
from errors import LLMError, fail_for
from ollama_client import chat_stream, list_tags

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
FIXTURES_DIR = HERE / "fixtures"
MODELS_DIR = Path(os.environ.get("MODELS_DIR", str(REPO_ROOT / "models")))

app = FastAPI(title="DevSLM inference-gateway", version="1.0.0")


@app.exception_handler(LLMError)
async def _llm_error_handler(_request: Request, exc: LLMError) -> JSONResponse:
    return _from_llm_error(exc)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
    model = body.get("model", "qwen-7b-lora")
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


@app.get("/v1/gpu/stats")
async def gpu_stats():
    return guard.cpu_stats()


# --------------------------------------------------------------------------------------
# /v1/jobs — model build / provenance (Ollama cannot train; §5.5)
# --------------------------------------------------------------------------------------

_JOBS: list[dict] | None = None


def _jobs() -> list[dict]:
    global _JOBS
    if _JOBS is None:
        path = FIXTURES_DIR / "jobs.json"
        _JOBS = json.loads(path.read_text())["jobs"] if path.exists() else []
    return _JOBS


@app.get("/v1/jobs")
async def list_jobs():
    return {"jobs": _jobs()}


@app.post("/v1/jobs")
async def create_job(request: Request):
    """Register a packaging job (e.g. `ollama create` from a customer adapter)."""
    body = await request.json()
    job = {
        "id": body.get("id") or f"build-{int(time.time())}",
        "name": body.get("name", "untitled build"),
        "baseModel": body.get("baseModel", "qwen2.5-coder-3b"),
        "method": body.get("method", "none"),
        "status": "queued",
        "progress": 0,
        "config": body.get("config", {}),
        "createdAt": _now_iso(),
        "completedAt": None,
    }
    _jobs().append(job)
    return job


@app.get("/v1/jobs/{job_id}/loss")
async def job_loss(job_id: str):
    """Replay a stored training log (`fixtures/loss-<id>.jsonl`) or a deterministic curve."""

    async def event_gen():
        log = FIXTURES_DIR / f"loss-{job_id}.jsonl"
        if log.exists():
            for line in log.read_text().splitlines():
                line = line.strip()
                if line:
                    yield {"data": line}
            yield {"data": "[DONE]"}
            return

        rng = random.Random(hash(job_id) & 0xFFFF)
        loss = 2.6
        for step in range(1, 151):
            loss = max(0.35, loss - 0.014 + (rng.random() - 0.5) * 0.05)
            if step % 10 == 0:
                yield {"data": json.dumps({"step": step, "loss": round(loss, 3)})}
            await asyncio.sleep(0.2)
        yield {"data": "[DONE]"}

    return EventSourceResponse(event_gen())


# --------------------------------------------------------------------------------------
# Static routes (contract_test.py hits the inference port directly; §5.6)
# --------------------------------------------------------------------------------------

def _read_models_json(name: str):
    return json.loads((MODELS_DIR / name).read_text())


@app.get("/api/models/benchmark")
async def benchmark():
    return _read_models_json("benchmark.json")


@app.get("/api/evaluation/runs")
async def evaluation_runs():
    return _read_models_json("evaluation-runs.json")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "inference-gateway", "ram_free_gib": round(guard.free_ram_gib(), 2)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8001")))
