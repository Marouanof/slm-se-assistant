"""CI/CD pipeline routes + SSE step logs. Also mounts the GitHub webhook."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from integrations.ci_webhook import PIPELINE_STEPS, RECENT_RUNS

router = APIRouter(prefix="/api/ci", tags=["ci"])

STEP_LOGS = {
    "checkout": ["Cloning acme/backend@ai-review/pr-142", "HEAD is now at a1b2c3d4"],
    "install": ["Resolved 42 packages", "Installed in 3.2s"],
    "lint": ["eslint: 0 errors, 3 warnings", "ruff: clean"],
    "build": ["vite build -> dist/ (184 KB gzip)", "build ok in 6.1s"],
    "test": ["pytest -q", "18 passed, 0 failed", "coverage 87%"],
    "scan": ["trivy: 0 critical, 2 medium", "secret-scan: clean"],
    "deploy": ["Uploading artifact", "Deployed to staging"],
}


@router.get("/runs")
def runs():
    return {"runs": RECENT_RUNS}


@router.get("/pipelines/{run_id}")
def pipeline(run_id: str):
    run = next((r for r in RECENT_RUNS if r["id"] == run_id), RECENT_RUNS[0])
    active_index = {"success": len(PIPELINE_STEPS), "failure": 4, "in_progress": 3}.get(run.get("conclusion") or run.get("status"), 3)
    steps = []
    for i, name in enumerate(PIPELINE_STEPS):
        if i < active_index:
            state = "done"
        elif i == active_index and (run.get("status") == "in_progress"):
            state = "active"
        else:
            state = "pending"
        steps.append({"name": name, "state": state})
    return {"run": run, "steps": steps}


@router.get("/runs/{run_id}/logs")
async def logs(run_id: str, step: str = "test"):
    async def gen():
        lines = STEP_LOGS.get(step, ["no output"])
        for line in lines:
            yield {"data": json.dumps({"step": step, "line": line})}
            await asyncio.sleep(0.25)
        yield {"data": json.dumps({"step": step, "done": True})}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())


@router.get("/pipelines/{run_id}/detail")
def pipeline_detail(run_id: str):
    run = next((r for r in RECENT_RUNS if r["id"] == run_id), None)
    if run is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "RUN_NOT_FOUND"}})
    return run
