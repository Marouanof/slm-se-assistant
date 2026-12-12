"""DevSLM backend entrypoint.

Run locally with `uvicorn main:app --reload`. The compose stack runs the same app
behind gunicorn/uvicorn workers.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlmodel import Session, select

from agents.llm_client import LLMError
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
from db.models import AgentRun, LLMTrace, utcnow
from db.seed import seed_all
from db.session import engine, get_session, init_db
from integrations import ci_webhook
from mcp import server as mcp_server


def _interrupt_stranded_runs() -> None:
    """Runs still marked ``running`` at startup were stranded by a crash or
    restart mid-stream; close them out so status never shows phantom work."""
    with Session(engine) as session:
        stranded = session.exec(select(AgentRun).where(AgentRun.status == "running")).all()
        for row in stranded:
            row.status = "interrupted"
            row.node = "startup"
            row.updated_at = utcnow()
            session.add(row)
        session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_all()
    _interrupt_stranded_runs()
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


@app.exception_handler(LLMError)
async def llm_error_handler(_: Request, exc: LLMError):
    """Map a contract error from the inference server onto the frozen error shape."""
    return JSONResponse(status_code=exc.status, content={"error": exc.as_error()})


@app.get("/api/ops/summary")
def ops_summary(session: Session = Depends(get_session)):
    """Aggregated LLMOps KPIs over the last 24h, computed from the LLMTrace table."""
    since = utcnow() - timedelta(hours=24)
    rows = session.exec(select(LLMTrace).where(LLMTrace.created_at >= since)).all()
    latencies = sorted(r.latency_ms for r in rows)

    def percentile(p: float) -> int:
        if not latencies:
            return 0
        return latencies[min(len(latencies) - 1, round((p / 100) * (len(latencies) - 1)))]

    return {
        "requestsPerDay": len(rows),
        "tokens": sum(r.tokens_in + r.tokens_out for r in rows),
        "costUsd": round(sum(r.cost_usd for r in rows), 4),
        "p50LatencyMs": percentile(50),
        "p95LatencyMs": percentile(95),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), reload=True)
