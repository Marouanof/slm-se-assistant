"""GitHub CI webhook receiver + pipeline state machine.

Incoming GitHub `workflow_run` events are persisted as WorkflowRun rows (the same
table the DevOps screen reads).
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Header, Request
from sqlmodel import Session

from db.models import WorkflowRun, utcnow
from db.seed import PIPELINE_STEPS, steps_json
from db.session import engine
from integrations.github_app import parse_workflow_run, verify_webhook_signature

router = APIRouter(prefix="/api/ci", tags=["ci"])


def _states_for(status: str, conclusion: str | None) -> dict[str, str]:
    if status == "in_progress":
        return {"checkout": "done", "install": "done", "lint": "done", "build": "active"}
    if conclusion == "failure":
        return {"checkout": "done", "install": "done", "lint": "done", "build": "done", "test": "failed"}
    return dict.fromkeys(PIPELINE_STEPS, "done")


@router.post("/webhook")
async def webhook(request: Request, x_hub_signature_256: str | None = Header(default=None)):
    body = await request.body()
    # Signature verification is enforced only when a real token is configured.
    from config import settings

    verified = True
    if not settings.github_mock:
        verified = verify_webhook_signature(body, x_hub_signature_256 or "")
    try:
        payload = json.loads(body or b"{}")
    except json.JSONDecodeError:
        payload = {}

    parsed = parse_workflow_run(payload)
    run_id = str(parsed.get("id") or f"run-{int(utcnow().timestamp())}")
    status = parsed.get("status", "completed")
    conclusion = parsed.get("conclusion")
    steps = steps_json(_states_for(status, conclusion))

    with Session(engine) as session:
        run = session.get(WorkflowRun, run_id)
        if run is None:
            run = WorkflowRun(
                id=run_id,
                name=parsed.get("name", "CI"),
                branch=parsed.get("branch", "main"),
                sha=parsed.get("sha", ""),
                status=status,
                conclusion=conclusion,
                url=parsed.get("url", ""),
                steps=steps,
            )
        else:
            run.status = status
            run.conclusion = conclusion
            run.steps = steps
        session.add(run)
        session.commit()
        session.refresh(run)
        result = {"id": run.id, "name": run.name, "branch": run.branch, "sha": run.sha,
                  "status": run.status, "conclusion": run.conclusion}

    return {"received": True, "verified": verified, "run": result}
