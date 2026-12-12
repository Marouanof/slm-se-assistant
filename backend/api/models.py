"""Model routes. Static benchmark/eval files are read from disk; jobs, GPU stats
and model availability are proxied straight to the mock inference server.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
from fastapi import APIRouter, Request
from sse_starlette.sse import EventSourceResponse

from config import settings

router = APIRouter(prefix="/api/models", tags=["models"])

MODELS_DIR = Path(settings.models_dir)


def _read(name: str) -> dict:
    path = MODELS_DIR / name
    if not path.exists():
        fixtures = Path(__file__).resolve().parent.parent.parent / "mock-llm" / "fixtures" / name
        return json.loads(fixtures.read_text())
    return json.loads(path.read_text())


async def _proxy(path: str, method: str = "GET", json_body: dict | None = None):
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.request(method, f"{settings.llm_base_url}{path}", json=json_body)
        return resp.json()


@router.get("/benchmark")
def benchmark():
    return _read("benchmark.json")


@router.get("/jobs")
async def jobs():
    return await _proxy("/v1/jobs")


@router.post("/jobs")
async def create_job(request: Request):
    body = await request.json()
    return await _proxy("/v1/jobs", "POST", body)


@router.get("/gpu")
async def gpu():
    return await _proxy("/v1/gpu/stats")


@router.get("/available")
async def available():
    return await _proxy("/v1/models")


@router.get("/jobs/{job_id}/loss")
async def job_loss(job_id: str):
    async def gen():
        url = f"{settings.llm_base_url}/v1/jobs/{job_id}/loss"
        timeout = httpx.Timeout(connect=5.0, read=None, write=30.0, pool=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream("GET", url) as resp:
                async for line in resp.aiter_lines():
                    if line.startswith("data:"):
                        yield {"data": line[len("data:"):].strip()}

    return EventSourceResponse(gen())
