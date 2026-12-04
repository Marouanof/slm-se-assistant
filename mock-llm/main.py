"""Mock inference server for DevSLM.

Implements the frozen `/v1/*` contract (see docs/contract.md) plus the two static
file routes that serve `models/benchmark.json` and `models/evaluation-runs.json`.

Everything here is deterministic so the E2E suite never flakes. Only this process
is a stand-in for real inference; the app around it is real.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

# --------------------------------------------------------------------------------------
# Paths & config
# --------------------------------------------------------------------------------------

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
FIXTURES_DIR = HERE / "fixtures"
MODELS_DIR = Path(os.environ.get("MODELS_DIR", REPO_ROOT / "models"))

FAIL_RATE = float(os.environ.get("MOCK_FAIL_RATE", "0.0"))

# `?fail=<CODE>` on /v1/chat/completions forces a specific contract error so the
# app's error-handling UI can be exercised deterministically. Values match
# docs/contract.md. (status, message, retryAfterMs)
FAIL_CODES: dict[str, tuple[int, str, int | None]] = {
    "MODEL_OVERLOADED": (503, "Queue depth 42", 3000),
    "MODEL_NOT_READY": (503, "Model is loading weights (est. 45s)", None),
    "CONTEXT_EXCEEDED": (413, "Context length 9250 exceeds limit 8192", None),
    "RATE_LIMITED": (429, "Rate limit exceeded", 2000),
    "SANDBOX_FAILED": (502, "Sandbox container exited with code 137", None),
    "INTERNAL": (500, "Internal inference error", None),
}

# Deterministic: seed from a fixed base. We still want variety per request, so we
# key everything off the request content rather than wall-clock randomness.
_seed_rng = random.Random(1337)

app = FastAPI(title="DevSLM mock-llm", version="1.0.0")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _error(code: str, message: str, status: int = 500, retry_after_ms: int | None = None):
    body: dict = {"error": {"code": code, "message": message}}
    if retry_after_ms is not None:
        body["error"]["retryAfterMs"] = retry_after_ms
    return JSONResponse(status_code=status, content=body)


# --------------------------------------------------------------------------------------
# Startup: seed the shared models/ directory from fixtures if empty
# --------------------------------------------------------------------------------------

def _seed_models_dir() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("benchmark.json", "evaluation-runs.json"):
        target = MODELS_DIR / name
        src = FIXTURES_DIR / name
        if not target.exists() and src.exists():
            shutil.copyfile(src, target)


def _load_chat_responses() -> list[tuple[list[str], str]]:
    path = FIXTURES_DIR / "chat_responses.json"
    raw = json.loads(path.read_text())
    table: list[tuple[list[str], str]] = []
    for key, response in raw.items():
        if key == "default":
            continue
        table.append(([k.strip().lower() for k in key.split("|")], response))
    table.append(([], raw.get("default", "OK.")))
    return table


CHAT_TABLE: list[tuple[list[str], str]] = []


@app.on_event("startup")
def _startup() -> None:
    global CHAT_TABLE
    _seed_models_dir()
    CHAT_TABLE = _load_chat_responses()


# --------------------------------------------------------------------------------------
# In-memory jobs (fine-tuning)
# --------------------------------------------------------------------------------------

JOBS: list[dict] = [
    {
        "id": "job-001",
        "name": "QLoRA · Qwen-7B",
        "baseModel": "qwen-7b",
        "method": "qlora",
        "status": "completed",
        "progress": 100,
        "config": {"r": 16, "alpha": 32, "lr": 2e-4, "epochs": 3},
        "createdAt": "2026-11-20T09:00:00Z",
        "completedAt": "2026-11-20T09:42:00Z",
    },
    {
        "id": "job-002",
        "name": "LoRA · Phi-3.5-mini",
        "baseModel": "phi-3.5-mini",
        "method": "lora",
        "status": "training",
        "progress": 0,
        "config": {"r": 8, "alpha": 16, "lr": 1e-4, "epochs": 2},
        "createdAt": _now_iso(),
        "completedAt": None,
    },
    {
        "id": "job-003",
        "name": "QLoRA · Qwen-1.5B",
        "baseModel": "qwen-1.5b",
        "method": "qlora",
        "status": "queued",
        "progress": 0,
        "config": {"r": 32, "alpha": 64, "lr": 3e-4, "epochs": 4},
        "createdAt": _now_iso(),
        "completedAt": None,
    },
]


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------

def _pick_response(messages: list[dict]) -> str:
    last_user = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            last_user = (m.get("content") or "").lower()
            break
    for keywords, response in CHAT_TABLE:
        if not keywords:
            continue
        if any(k in last_user for k in keywords):
            return response
    # default entry is last with empty keywords
    for keywords, response in CHAT_TABLE:
        if not keywords:
            return response
    return "OK."


def _chunk_text(text: str) -> list[str]:
    """Split into small token-ish chunks so the stream looks real."""
    words = text.split(" ")
    chunks: list[str] = []
    for i, w in enumerate(words):
        chunks.append(w if i == len(words) - 1 else w + " ")
    return chunks


# --------------------------------------------------------------------------------------
# /v1/chat/completions
# --------------------------------------------------------------------------------------

@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    # Deterministic error injection for exercising the app's error UI.
    fail = request.query_params.get("fail")
    if fail:
        spec = FAIL_CODES.get(fail.upper())
        if spec is None:
            return _error("INTERNAL", f"unknown fail code {fail}", 400)
        status, message, retry_after_ms = spec
        return _error(fail.upper(), message, status, retry_after_ms=retry_after_ms)

    if FAIL_RATE > 0 and _seed_rng.random() < FAIL_RATE:
        return _error("MODEL_OVERLOADED", "Queue depth 42", 503, retry_after_ms=3000)

    body = await request.json()
    messages = body.get("messages", [])
    model = body.get("model", "qwen-7b-lora")
    stream = body.get("stream", True)

    response_text = _pick_response(messages)
    chunks = _chunk_text(response_text)

    # Deterministic-ish token accounting.
    prompt_tokens = 420 + 12 * len(messages) + sum(len(m.get("content", "")) // 4 for m in messages)
    completion_tokens = len(chunks)
    ttft_ms = 240
    latency_ms = 1180 + completion_tokens * 4

    if not stream:
        return {
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": response_text}}],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "latency_ms": latency_ms,
                "ttft_ms": ttft_ms,
            },
        }

    async def event_gen():
        # TTFT: pause before the first token.
        await asyncio.sleep(ttft_ms / 1000.0)
        for c in chunks:
            await asyncio.sleep(0.02)
            yield {"data": json.dumps({"choices": [{"delta": {"content": c}}]})}
        yield {
            "data": json.dumps(
                {
                    "usage": {
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "latency_ms": latency_ms,
                        "ttft_ms": ttft_ms,
                    }
                }
            )
        }
        yield {"data": "[DONE]"}

    return EventSourceResponse(event_gen())


# --------------------------------------------------------------------------------------
# /v1/models, /v1/gpu/stats
# --------------------------------------------------------------------------------------

@app.get("/v1/models")
async def list_models():
    return {
        "models": [
            {"id": "qwen-7b-lora", "ready": True, "quant": "int8", "ctx": 8192},
            {"id": "phi-3.5-mini", "ready": True, "quant": "fp16", "ctx": 4096},
            {"id": "qwen-1.5b", "ready": False, "quant": "int4", "ctx": 8192},
        ]
    }


@app.get("/v1/gpu/stats")
async def gpu_stats():
    # Deterministic-ish jitter derived from the current second so the UI animates.
    t = int(time.time())
    rng = random.Random(t)
    vram_used = round(17.8 + rng.random() * 1.4, 1)
    return {
        "vramUsed": vram_used,
        "vramTotal": 24,
        "utilPct": rng.randint(88, 98),
        "tempC": rng.randint(64, 72),
        "powerW": rng.randint(295, 330),
        "ts": _now_iso(),
    }


# --------------------------------------------------------------------------------------
# /v1/jobs
# --------------------------------------------------------------------------------------

@app.get("/v1/jobs")
async def list_jobs():
    return {"jobs": JOBS}


@app.post("/v1/jobs")
async def create_job(request: Request):
    body = await request.json()
    job = {
        "id": f"job-{uuid.uuid4().hex[:6]}",
        "name": body.get("name", "untitled"),
        "baseModel": body.get("baseModel", "qwen-7b"),
        "method": body.get("method", "qlora"),
        "status": "training",
        "progress": 0,
        "config": body.get("config", {"r": 16, "alpha": 32, "lr": 2e-4, "epochs": 3}),
        "createdAt": _now_iso(),
        "completedAt": None,
    }
    JOBS.append(job)
    return job


@app.get("/v1/jobs/{job_id}/loss")
async def job_loss(job_id: str):
    """Stream a deterministic loss curve over ~30s (150 steps @ ~0.2s)."""

    async def event_gen():
        rng = random.Random(hash(job_id) & 0xFFFF)
        total_steps = 150
        loss = 2.6
        for step in range(1, total_steps + 1):
            loss = max(0.35, loss - 0.014 + (rng.random() - 0.5) * 0.05)
            if step % 10 == 0:
                yield {"data": json.dumps({"step": step, "loss": round(loss, 3)})}
            await asyncio.sleep(0.2)
        yield {"data": "[DONE]"}

    return EventSourceResponse(event_gen())


# --------------------------------------------------------------------------------------
# Static file routes (read from disk; written by this service on startup)
# --------------------------------------------------------------------------------------

def _read_models_json(name: str):
    path = MODELS_DIR / name
    if not path.exists():
        _seed_models_dir()
    return json.loads(path.read_text())


@app.get("/api/models/benchmark")
async def benchmark():
    return _read_models_json("benchmark.json")


@app.get("/api/evaluation/runs")
async def evaluation_runs():
    return _read_models_json("evaluation-runs.json")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "mock-llm"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8001")))
