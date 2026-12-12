"""CI/CD pipeline routes + SSE step logs. Reads the WorkflowRun table.

The GitHub webhook (integrations/ci_webhook.py) writes runs; this module only reads.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sse_starlette.sse import EventSourceResponse
from sqlmodel import Session, select

from db.models import WorkflowRun
from db.session import get_session

router = APIRouter(prefix="/api/ci", tags=["ci"])


def _public(run: WorkflowRun) -> dict:
    return {
        "id": run.id,
        "name": run.name,
        "branch": run.branch,
        "sha": run.sha,
        "status": run.status,
        "conclusion": run.conclusion,
        "createdAt": run.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _steps(run: WorkflowRun) -> list[dict]:
    try:
        return json.loads(run.steps or "[]")
    except json.JSONDecodeError:
        return []


def _get(session: Session, run_id: str) -> WorkflowRun:
    run = session.get(WorkflowRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "RUN_NOT_FOUND", "message": run_id}})
    return run


@router.get("/runs")
def runs(session: Session = Depends(get_session)):
    rows = session.exec(select(WorkflowRun).order_by(WorkflowRun.created_at.desc())).all()
    return {"runs": [_public(r) for r in rows]}


@router.get("/pipelines/{run_id}")
def pipeline(run_id: str, session: Session = Depends(get_session)):
    run = _get(session, run_id)
    steps = [{"name": s.get("name"), "state": s.get("state", "pending")} for s in _steps(run)]
    return {"run": _public(run), "steps": steps}


@router.get("/runs/{run_id}/logs")
async def logs(run_id: str, step: str = "test", session: Session = Depends(get_session)):
    run = _get(session, run_id)
    match = next((s for s in _steps(run) if s.get("name") == step), None)
    lines: list[str] = list(match.get("logs", [])) if match else []

    async def gen():
        for line in lines:
            yield {"data": json.dumps({"step": step, "line": line})}
        yield {"data": json.dumps({"step": step, "done": True})}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())


@router.get("/pipelines/{run_id}/detail")
def pipeline_detail(run_id: str, session: Session = Depends(get_session)):
    return _public(_get(session, run_id))
