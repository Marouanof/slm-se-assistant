"""Security routes: real threat counts/feed, safeguard toggles, approvals,
audit, and a repository security scan over real GitHub file contents.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session, func, select
from sse_starlette.sse import EventSourceResponse

from api.common import github_error, repo_identity, severity_counts
from api.deploy import execute_approval, parse_payload
from api.quality import (
    PythonStaticAdapter,
    SecretPatternAdapter,
    SupplyChainAdapter,
    _record_scan,
    _scan_out,
)
from db.models import Approval, AuditLog, Finding, ScanRun, ThreatEvent
from db.session import engine, get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured
from security import approval as approval_mod, audit
from security import input_filter, redteam
from security.flags import FLAG_NAMES, all_flags, set_flag
from security.pipeline import secure_tool_call

router = APIRouter(prefix="/api/security", tags=["security"])

SCAN_CATEGORY = "security-scan"
SCAN_TOOLS = [PythonStaticAdapter(), SecretPatternAdapter(), SupplyChainAdapter()]
MAX_SCAN_FILES = 60
MAX_SCAN_CHARS = 60_000


def _to_utc_iso(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat()
    return dt.astimezone(timezone.utc).isoformat()


@router.get("/counts")
def counts(window: str = "24h", session: Session = Depends(get_session)):
    def _count(category: str) -> int:
        return int(
            session.exec(
                select(func.count()).select_from(ThreatEvent).where(ThreatEvent.category == category)
            ).one()
            or 0
        )

    threats_detected = int(session.exec(select(func.count()).select_from(ThreatEvent)).one() or 0)
    blocked_prompts = _count("input_blocked")
    tool_violations = _count("tool_blocked")
    output_redacted = _count("output_redacted")
    input_secrets = _count("input_secret_scrubbed")
    pending_approvals = int(
        session.exec(
            select(func.count()).select_from(Approval).where(Approval.status == "pending")
        ).one()
        or 0
    )

    return {
        "window": window,
        # Overview metrics
        "threatsDetected": threats_detected,
        "blockedRequests": blocked_prompts + tool_violations,
        "secretsDetected": output_redacted + input_secrets,
        "pendingApprovals": pending_approvals,
        # Legacy fields preserved for API compatibility
        "blockedPrompts": blocked_prompts,
        "secretsFiltered": output_redacted,
        "toolViolations": tool_violations,
        "unsafeOutputs": output_redacted,
    }


def _threat_public(t: ThreatEvent) -> dict:
    return {
        "id": t.id,
        "category": t.category,
        "severity": t.severity,
        "detector": t.detector,
        "detail": t.detail,
        "rawInput": t.raw_input,
        "action": t.action,
        "agentId": t.agent_id,
        "createdAt": _to_utc_iso(t.created_at),
    }


@router.get("/threats")
async def threats(request: Request):
    """Live threat feed: real events written by the security pipeline."""

    def fetch(after_id: int) -> list[ThreatEvent]:
        with Session(engine) as session:
            return list(
                session.exec(
                    select(ThreatEvent).where(ThreatEvent.id > after_id).order_by(ThreatEvent.id.asc())
                ).all()
            )

    def latest() -> list[ThreatEvent]:
        with Session(engine) as session:
            return list(
                session.exec(select(ThreatEvent).order_by(ThreatEvent.id.desc()).limit(50)).all()
            )

    async def gen():
        rows = latest()
        for t in reversed(rows):
            yield {"data": json.dumps(_threat_public(t))}
        last_id = max((t.id for t in rows), default=0)
        while not await request.is_disconnected():
            await asyncio.sleep(2)
            for t in fetch(last_id):
                last_id = max(last_id, t.id)
                yield {"data": json.dumps(_threat_public(t))}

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


async def _resolve(approval_id: int, status: str, session: Session):
    row = session.get(Approval, approval_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "APPROVAL_NOT_FOUND"}})
    if row.status != "pending":
        raise HTTPException(
            status_code=409,
            detail={
                "error": {
                    "code": "APPROVAL_ALREADY_RESOLVED",
                    "message": f"Approval #{approval_id} was already {row.status}.",
                }
            },
        )
    deployment = None
    if status == "approved" and row.tool_name == "deploy":
        payload = parse_payload(row.payload)
        if payload.get("repo"):
            deployment = await execute_approval(payload)
    resolved = approval_mod.resolve(approval_id, status)
    audit.log(f"approval_{status}", row.agent_id, row.tool_name, {"approval": row.id})
    return {"id": resolved.id, "status": resolved.status, "deployment": deployment}


@router.post("/approvals/{approval_id}/approve")
async def approve(approval_id: int, session: Session = Depends(get_session)):
    return await _resolve(approval_id, "approved", session)


@router.post("/approvals/{approval_id}/deny")
async def deny(approval_id: int, session: Session = Depends(get_session)):
    return await _resolve(approval_id, "denied", session)


@router.get("/audit")
def audit_log(limit: int = 100, session: Session = Depends(get_session)):
    rows = session.exec(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
    return [
        {"id": a.id, "action": a.action, "agentId": a.agent_id, "tool": a.tool_name,
         "detail": a.detail, "userId": a.user_id, "createdAt": a.created_at.isoformat()}
        for a in rows
    ]


def _finding_public(f: Finding) -> dict:
    return {"id": f.id, "repo": f.repo, "path": f.path, "line": f.line, "severity": f.severity,
            "message": f.message, "category": f.category, "status": f.status}


class ScanBody(BaseModel):
    repo: str
    path: str | None = None
    ref: str | None = None


@router.post("/scan")
async def scan(body: ScanBody, session: Session = Depends(get_session)):
    repo = repo_identity(session, body.repo)
    try:
        if body.path:
            files = {body.path: await github_app.get_file(repo, body.path, ref=body.ref) or ""}
        else:
            info = await github_app.get_repo(repo)
            ref = body.ref or info.get("default_branch") or "main"
            tree = await github_app.get_tree(repo, ref, repo.split("/")[-1])
            paths = [p for p in github_app.flatten_tree(tree) if github_app.is_text_path(p)]
            files = {}
            for path in paths[:MAX_SCAN_FILES]:
                content = await github_app.get_file(repo, path, ref=ref)
                if content is not None:
                    files[path] = content[:MAX_SCAN_CHARS]
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc

    issues: list[dict] = []
    tool_results: list[dict] = []
    for adapter in SCAN_TOOLS:
        adapter_issues: list[dict] = []
        for path, content in files.items():
            # The AST adapter only understands Python; running it over README /
            # requirements files produced bogus critical "syntax-error"
            # findings that then polluted the quality tiles.
            if adapter.tool == "python-static" and not path.lower().endswith(".py"):
                continue
            for issue in adapter.run(path, content).get("issues", []):
                if adapter.tool == "python-static" and issue.get("severity") == "info":
                    continue
                adapter_issues.append({**issue, "rule": f"{adapter.tool}/{issue.get('rule', '')}"})
        issues.extend(adapter_issues)
        tool_results.append({"tool": adapter.tool, "available": True, "issues": adapter_issues})

    for old in session.exec(
        select(Finding).where(Finding.repo == repo, Finding.category == SCAN_CATEGORY)
    ).all():
        session.delete(old)
    for issue in issues:
        session.add(
            Finding(
                pr_id=None,
                repo=repo,
                path=issue.get("path", ""),
                line=int(issue.get("line", 0)),
                category=SCAN_CATEGORY,
                severity=issue.get("severity", "info"),
                message=f"{issue.get('rule')}: {issue.get('message', '')}",
            )
        )
    session.commit()
    counts = severity_counts(issues)
    run = _record_scan(session, "security", repo, body.path or "", body.ref or "", len(files), tool_results, counts)
    audit.log("security_scan", "security", "scan_repository",
              {"repo": repo, "files": len(files), "findings": len(issues)})
    return {
        "jobId": f"sec-{uuid.uuid4().hex[:8]}",
        "status": "completed",
        "repo": repo,
        "filesScanned": len(files),
        "findings": len(issues),
        "runId": run.id,
    }


@router.get("/scans")
def scans(
    repo: str = "",
    limit: int = 30,
    session: Session = Depends(get_session),
):
    """Persisted security-scan history (optionally scoped to a repo)."""
    stmt = select(ScanRun).where(ScanRun.kind == "security")
    if repo:
        stmt = stmt.where(ScanRun.repo == repo)
    stmt = stmt.order_by(ScanRun.created_at.desc()).limit(max(1, min(limit, 200)))
    return [_scan_out(row) for row in session.exec(stmt).all()]


_SEVERITY_RANK = {"critical": 0, "warning": 1, "info": 2}


@router.get("/findings")
def findings(repo: str = "", session: Session = Depends(get_session)):
    if not repo:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    rows = list(
        session.exec(
            select(Finding)
            .where(Finding.repo == repo, Finding.category == SCAN_CATEGORY)
            .order_by(Finding.path, Finding.line)
        ).all()
    )
    rows.sort(key=lambda f: (_SEVERITY_RANK.get(f.severity, 3), f.path, f.line))
    return [_finding_public(row) for row in rows]


class CheckInputBody(BaseModel):
    text: str
    context: str = ""


@router.post("/check-input")
def check_input(body: CheckInputBody):
    found = input_filter.scan(body.text)
    return {"safe": not found, "threats": found}


@router.get("/redteam")
def redteam_report():
    """Measured detection rates over the labelled red-team corpus.

    Runs the input filter across direct/indirect injection, jailbreak and
    leakage attacks plus benign controls, returning per-category detection rates
    and overall precision/recall/F1 + false-positive rate.
    """
    return redteam.run_harness()


class ToolTriggerBody(BaseModel):
    agent_id: str = "devops"
    tool: str = "deploy"
    payload: dict = {}


@router.post("/simulate-tool")
async def simulate_tool(body: ToolTriggerBody):
    """Run a tool call through the whole middleware pipeline.

    With Human-in-the-loop on, a destructive tool returns APPROVAL_REQUIRED (409)
    and leaves a pending approval; with it off the tool executes in the sandbox.
    """
    result = await secure_tool_call(body.agent_id, body.tool, body.payload, wait_timeout=0)
    return {"status": "executed", "tool": body.tool, "result": result}
