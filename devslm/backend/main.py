"""DevSLM backend entrypoint.

Run locally with `uvicorn main:app --reload`. The compose stack runs the same app
behind gunicorn/uvicorn workers.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api import (
    agents,
    analyze,
    auth,
    ci,
    deploy,
    evaluation,
    metrics,
    models,
    quality,
    repos,
    security,
    tests,
)
from db.seed import seed_all
from db.session import init_db
from integrations import ci_webhook
from mcp import server as mcp_server


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_all()
    yield


app = FastAPI(title="DevSLM API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(repos.router)
app.include_router(metrics.router)
app.include_router(agents.router)
app.include_router(analyze.router)
app.include_router(tests.router)
app.include_router(quality.router)
app.include_router(models.router)
app.include_router(evaluation.router)
app.include_router(ci.router)
app.include_router(ci_webhook.router)
app.include_router(deploy.router)
app.include_router(security.router)
app.include_router(mcp_server.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/ops/summary")
def ops_summary():
    return {"requestsPerDay": 1284, "tokens": 1_820_000, "costUsd": 12.4, "p50LatencyMs": 1180, "p95LatencyMs": 2420}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), reload=True)
