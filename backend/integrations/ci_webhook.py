"""GitHub CI webhook receiver.

Incoming GitHub `workflow_run` events are persisted as WorkflowRun rows. The run's
job/step detail and logs are fetched live from the GitHub Actions API by
`api/ci.py`, so this receiver only stores the run identity/state.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Header, HTTPException, Request
from sqlmodel import Session

from config import settings
from db.models import WorkflowRun, utcnow
from db.session import engine
from integrations.github_app import parse_workflow_run, verify_webhook_signature

router = APIRouter(prefix="/api/ci", tags=["ci"])


@router.post("/webhook")
async def webhook(request: Request, x_hub_signature_256: str | None = Header(default=None)):
    body = await request.body()

    if not settings.github_webhook_secret:
        raise HTTPException(
            status_code=503,
            detail={"error": {"code": "WEBHOOK_NOT_CONFIGURED", "message": "GITHUB_WEBHOOK_SECRET is not set"}},
        )
    if not verify_webhook_signature(body, x_hub_signature_256 or ""):
        raise HTTPException(status_code=401, detail={"error": {"code": "INVALID_SIGNATURE"}})
    verified = True

    try:
        payload = json.loads(body or b"{}")
    except json.JSONDecodeError:
        payload = {}

    parsed = parse_workflow_run(payload)
    run_id = str(parsed.get("id") or f"run-{int(utcnow().timestamp())}")
    status = parsed.get("status", "completed")
    conclusion = parsed.get("conclusion")

    with Session(engine) as session:
        run = session.get(WorkflowRun, run_id)
        if run is None:
            run = WorkflowRun(
                id=run_id,
                repo=parsed.get("repo", ""),
                name=parsed.get("name", "CI"),
                branch=parsed.get("branch", "main"),
                sha=parsed.get("sha", ""),
                status=status,
                conclusion=conclusion,
                url=parsed.get("url", ""),
            )
        else:
            run.repo = parsed.get("repo", run.repo)
            run.status = status
            run.conclusion = conclusion
            run.url = parsed.get("url", run.url)
        session.add(run)
        session.commit()
        session.refresh(run)
        result = {
            "id": run.id,
            "repo": run.repo,
            "name": run.name,
            "branch": run.branch,
            "sha": run.sha,
            "status": run.status,
            "conclusion": run.conclusion,
        }

    return {"received": True, "verified": verified, "run": result}
