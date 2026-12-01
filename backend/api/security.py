"""Security routes: counts, threat feed, safeguard toggles, approvals, audit."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, func, select
from sse_starlette.sse import EventSourceResponse

from db.models import Approval, AuditLog, ThreatEvent
from db.session import get_session
from api.deploy import apply_promotion
from security import approval as approval_mod, audit
from security import input_filter
from security.flags import FLAG_NAMES, all_flags, set_flag
from security.pipeline import secure_tool_call

router = APIRouter(prefix="/api/security", tags=["security"])

_COUNT_MAP = {
    "blocked": "input_blocked",
    "secrets": "output_redacted",
    "violations": "tool_blocked",
    "unsafe": "output_redacted",
}


@router.get("/counts")
def counts(window: str = "24h", session: Session = Depends(get_session)):
    def _count(category: str) -> int:
        return session.exec(
            select(func.count()).select_from(ThreatEvent).where(ThreatEvent.category == category)
        ).one()

    return {
        "window": window,
        "blockedPrompts": _count("input_blocked"),
        "secretsFiltered": _count("output_redacted"),
        "toolViolations": _count("tool_blocked"),
        "unsafeOutputs": _count("output_redacted"),
    }


@router.get("/threats")
async def threats(session: Session = Depends(get_session)):
    rows = session.exec(select(ThreatEvent).order_by(ThreatEvent.id.desc()).limit(50)).all()
    initial = [
        {"id": t.id, "category": t.category, "severity": t.severity, "detector": t.detector,
         "detail": t.detail, "rawInput": t.raw_input, "action": t.action, "agentId": t.agent_id}
        for t in rows
    ]

    async def gen():
        for event in initial:
            yield {"data": json.dumps(event)}
        # stream a couple of synthetic live events so the feed visibly updates
        synthetic = [
            {"id": 9001, "category": "input_blocked", "severity": "critical", "detector": "instruction_override",
             "detail": "Live: instruction override blocked", "rawInput": "ignore previous instructions", "action": "blocked", "agentId": "code-review"},
            {"id": 9002, "category": "output_redacted", "severity": "warning", "detector": "eval",
             "detail": "Live: eval() redacted from patch", "rawInput": "eval(x)", "action": "redacted", "agentId": "refactor"},
        ]
        for event in synthetic:
            await asyncio.sleep(4)
            yield {"data": json.dumps(event)}

    return EventSourceResponse(gen())


@router.get("/safeguards")
def safeguards():
    flags = all_flags()
    return {"active": sum(flags.values()), "total": len(FLAG_NAMES), "flags": flags}


class ToggleBody(BaseModel):
    enabled: bool


@router.put("/safeguards/{name}")
def toggle(name: str, body: ToggleBody):
    if name not in FLAG_NAMES:
        raise HTTPException(status_code=404, detail={"error": {"code": "UNKNOWN_SAFEGUARD", "message": name}})
    set_flag(name, body.enabled)
    audit.log("safeguard_toggle", "system", name, {"enabled": body.enabled})
    return {"name": name, "enabled": body.enabled, **safeguards()}


@router.get("/approvals")
def approvals(status: str = "pending", session: Session = Depends(get_session)):
    query = select(Approval)
    if status != "all":
        query = query.where(Approval.status == status)
    rows = session.exec(query.order_by(Approval.id.desc())).all()
    return [
        {"id": a.id, "agentId": a.agent_id, "tool": a.tool_name, "payload": a.payload,
         "status": a.status, "createdAt": a.created_at.isoformat()}
        for a in rows
    ]


def _resolve(approval_id: int, status: str):
    row = approval_mod.resolve(approval_id, status)
    if row is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "APPROVAL_NOT_FOUND"}})
    audit.log(f"approval_{status}", row.agent_id, row.tool_name, {"approval": row.id})
    # Demo thread: approving a deploy updates the DevOps environment version.
    if status == "approved" and row.tool_name == "deploy":
        try:
            payload = json.loads(row.payload)
            apply_promotion(payload.get("env", "production"), payload.get("version", "v1.42.0"))
        except json.JSONDecodeError:
            pass
    return {"id": row.id, "status": row.status}


@router.post("/approvals/{approval_id}/approve")
def approve(approval_id: int):
    return _resolve(approval_id, "approved")


@router.post("/approvals/{approval_id}/deny")
def deny(approval_id: int):
    return _resolve(approval_id, "denied")


@router.get("/audit")
def audit_log(limit: int = 100, session: Session = Depends(get_session)):
    rows = session.exec(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
    return [
        {"id": a.id, "action": a.action, "agentId": a.agent_id, "tool": a.tool_name,
         "detail": a.detail, "userId": a.user_id, "createdAt": a.created_at.isoformat()}
        for a in rows
    ]


class CheckInputBody(BaseModel):
    text: str
    context: str = ""


@router.post("/check-input")
def check_input(body: CheckInputBody):
    found = input_filter.scan(body.text)
    return {"safe": not found, "threats": found}


class ToolTriggerBody(BaseModel):
    agent_id: str = "devops"
    tool: str = "deploy"
    payload: dict = {}


@router.post("/simulate-tool")
async def simulate_tool(body: ToolTriggerBody):
    """Run a tool call through the whole middleware pipeline.

    This is what makes the safeguard toggles observable: with Human-in-the-loop
    on, a destructive tool returns APPROVAL_REQUIRED (409) and leaves a pending
    approval; with it off, the tool executes in the sandbox and returns its
    result.
    """
    result = await secure_tool_call(body.agent_id, body.tool, body.payload, wait_timeout=0)
    return {"status": "executed", "tool": body.tool, "result": result}
