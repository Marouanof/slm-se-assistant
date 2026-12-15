"""LLMOps API: aggregate KPIs, agent trajectories and the versioned registries
(prompts, datasets, evaluations).

Every figure is computed from stored state or live inference telemetry; nothing
is fabricated. Registries are DB-backed (``llmops/registry.py``) and degrade to
empty lists before anything has been registered.
"""

from __future__ import annotations

import json
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from db.models import LLMTrace, Trajectory, utcnow
from db.session import get_session
from llmops import registry

router = APIRouter(prefix="/api/ops", tags=["ops"])


@router.get("/summary")
def summary(session: Session = Depends(get_session)):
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


def _trajectory_public(row: Trajectory) -> dict:
    try:
        steps = json.loads(row.steps or "[]")
    except ValueError:
        steps = []
    return {
        "id": row.id,
        "threadId": row.thread_id,
        "repo": row.repo,
        "pr": row.pr_number,
        "status": row.status,
        "stoppedReason": row.stopped_reason,
        "iterations": row.iterations,
        "tokens": row.tokens,
        "costUsd": row.cost_usd,
        "steps": steps,
        "createdAt": row.created_at.isoformat(),
    }


@router.get("/trajectories")
def trajectories(limit: int = 50, session: Session = Depends(get_session)):
    """Recent agent-workflow trajectories (LLMOps trace explorer)."""
    rows = session.exec(
        select(Trajectory).order_by(Trajectory.created_at.desc()).limit(max(1, min(limit, 200)))
    ).all()
    return {"trajectories": [_trajectory_public(r) for r in rows]}


@router.get("/trajectories/{traj_id}")
def trajectory(traj_id: int, session: Session = Depends(get_session)):
    row = session.get(Trajectory, traj_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "TRAJECTORY_NOT_FOUND"}})
    return _trajectory_public(row)


# --- prompt registry -------------------------------------------------------------------


class PromptBody(BaseModel):
    name: str
    content: str
    label: str = "production"
    notes: str = ""


@router.get("/prompts")
def prompts(name: str | None = None, session: Session = Depends(get_session)):
    """All registered prompts grouped by name, newest version first."""
    return {"prompts": registry.list_prompts(session, name)}


@router.post("/prompts", status_code=201)
def register_prompt(body: PromptBody, session: Session = Depends(get_session)):
    """Register a new immutable version of a prompt (dedup by content hash)."""
    if not body.name.strip() or not body.content.strip():
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "INVALID_PROMPT", "message": "name and content are required"}},
        )
    row = registry.register_prompt(
        session, body.name.strip(), body.content, label=body.label, notes=body.notes
    )
    return {
        "id": row.id,
        "name": row.name,
        "version": row.version,
        "hash": row.hash,
        "label": row.label,
    }


# --- dataset registry ------------------------------------------------------------------


class DatasetBody(BaseModel):
    name: str
    tasks: list[str] = []
    source: str = ""
    rows: int = 0
    split: str = "test"
    description: str = ""


@router.get("/datasets")
def datasets(session: Session = Depends(get_session)):
    """Registered datasets, plus the live benchmark inventory when packaged."""
    return {"datasets": registry.list_datasets(session)}


@router.post("/datasets", status_code=201)
def register_dataset(body: DatasetBody, session: Session = Depends(get_session)):
    if not body.name.strip():
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "INVALID_DATASET", "message": "name is required"}},
        )
    row = registry.register_dataset(
        session, body.name.strip(), tasks=body.tasks, source=body.source,
        rows=body.rows, split=body.split, description=body.description,
    )
    return registry._dataset_public(row)


# --- evaluation registry ---------------------------------------------------------------


@router.get("/evaluations")
def evaluations(session: Session = Depends(get_session)):
    """Evaluation registry: runs indexed by dataset with per-model headline metrics."""
    return registry.evaluation_index(session)
