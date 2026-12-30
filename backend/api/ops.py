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
    """Aggregated LLMOps KPIs over the last 24h, computed from the LLMTrace table.

    Reports latency (p50/p95), time-to-first-token (p50/p95), the input/output
    token split and a per-model breakdown, so model versions and inference
    performance can be monitored side by side. Everything is derived from stored
    traces — nothing is fabricated.
    """
    since = utcnow() - timedelta(hours=24)
    rows = session.exec(select(LLMTrace).where(LLMTrace.created_at >= since)).all()

    def percentile(values: list[int], p: float) -> int:
        if not values:
            return 0
        ordered = sorted(values)
        return ordered[min(len(ordered) - 1, round((p / 100) * (len(ordered) - 1)))]

    latencies = [r.latency_ms for r in rows]
    ttfts = [r.ttft_ms for r in rows if r.ttft_ms]

    by_model: dict[str, dict] = {}
    for r in rows:
        entry = by_model.setdefault(r.model or "unknown", {
            "model": r.model or "unknown", "requests": 0, "inputTokens": 0,
            "outputTokens": 0, "costUsd": 0.0, "_latencies": [],
        })
        entry["requests"] += 1
        entry["inputTokens"] += r.tokens_in
        entry["outputTokens"] += r.tokens_out
        entry["costUsd"] += r.cost_usd
        entry["_latencies"].append(r.latency_ms)
    models = []
    for entry in sorted(by_model.values(), key=lambda e: e["requests"], reverse=True):
        models.append({
            "model": entry["model"],
            "requests": entry["requests"],
            "inputTokens": entry["inputTokens"],
            "outputTokens": entry["outputTokens"],
            "costUsd": round(entry["costUsd"], 4),
            "p50LatencyMs": percentile(entry["_latencies"], 50),
            "p95LatencyMs": percentile(entry["_latencies"], 95),
        })

    input_tokens = sum(r.tokens_in for r in rows)
    output_tokens = sum(r.tokens_out for r in rows)
    return {
        "requestsPerDay": len(rows),
        "tokens": input_tokens + output_tokens,
        "inputTokens": input_tokens,
        "outputTokens": output_tokens,
        "costUsd": round(sum(r.cost_usd for r in rows), 4),
        "p50LatencyMs": percentile(latencies, 50),
        "p95LatencyMs": percentile(latencies, 95),
        "ttftP50Ms": percentile(ttfts, 50),
        "ttftP95Ms": percentile(ttfts, 95),
        "models": models,
    }


@router.get("/optimization")
def optimization(limit: int = 200, session: Session = Depends(get_session)):
    """Measured context/token optimization aggregated from stored trajectories.

    Sums the per-step context-compression saving (``savedTokens``) recorded by the
    workflow, so token reduction is reported from real runs — a zero here means no
    context was compressed yet, never a fabricated improvement.
    """
    rows = session.exec(
        select(Trajectory).order_by(Trajectory.created_at.desc()).limit(max(1, min(limit, 1000)))
    ).all()
    saved_total = 0
    context_total = 0
    compressed_steps = 0
    for row in rows:
        try:
            steps = json.loads(row.steps or "[]")
        except ValueError:
            steps = []
        for step in steps if isinstance(steps, list) else []:
            if not isinstance(step, dict):
                continue
            saved = int(step.get("savedTokens") or 0)
            saved_total += saved
            context_total += int(step.get("contextTokens") or 0)
            if saved > 0:
                compressed_steps += 1
    base = context_total + saved_total
    return {
        "trajectories": len(rows),
        "compressedSteps": compressed_steps,
        "contextTokens": context_total,
        "tokensSaved": saved_total,
        "reductionPct": round(saved_total / base, 4) if base else 0.0,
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
