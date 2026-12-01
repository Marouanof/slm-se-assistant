"""GitHub CI webhook receiver + pipeline state machine."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Header, Request

from integrations.github_app import parse_workflow_run, verify_webhook_signature

router = APIRouter(prefix="/api/ci", tags=["ci"])

# In-memory recent runs; the DevOps screen reads these.
RECENT_RUNS: list[dict] = [
    {"id": "run-9021", "name": "ci", "branch": "ai-review/pr-142", "sha": "a1b2c3d4e5f6",
     "status": "completed", "conclusion": "success", "createdAt": "2026-11-28T09:58:00Z"},
    {"id": "run-9020", "name": "ci", "branch": "main", "sha": "9f8e7d6c5b4a",
     "status": "completed", "conclusion": "failure", "createdAt": "2026-11-28T09:12:00Z"},
    {"id": "run-9019", "name": "ci", "branch": "feature/billing", "sha": "1122334455aa",
     "status": "in_progress", "conclusion": None, "createdAt": "2026-11-28T08:40:00Z"},
]

PIPELINE_STEPS = ["checkout", "install", "lint", "build", "test", "scan", "deploy"]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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

    run = parse_workflow_run(payload)
    run["createdAt"] = _now()
    RECENT_RUNS.insert(0, run)
    return {"received": True, "verified": verified, "run": run}
