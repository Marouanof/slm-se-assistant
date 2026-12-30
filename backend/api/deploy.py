"""Deployment routes.

Promote/rollback create a pending approval. When a human approves on the
Security screen the backend creates a real GitHub deployment and deployment
status. If GitHub rejects the request (permissions, missing ref) the approval
endpoint returns that integration error — it never reports a fake success.
Environment health is a real HTTP probe against the configured URL.
"""

from __future__ import annotations

import json

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from api.common import github_error
from db.models import DeploymentRecord, Environment, utcnow
from db.session import engine, get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured
from security import approval as approval_mod, audit

router = APIRouter(prefix="/api/deploy", tags=["deploy"])

_ENV_ORDER = {"staging": 0, "canary": 1, "production": 2}


def health_of(url: str) -> str:
    """Real HTTP health probe with a 2s timeout."""
    if not url:
        return "unknown"
    try:
        resp = httpx.get(url, timeout=2)
        return "healthy" if resp.status_code < 400 else "degraded"
    except httpx.HTTPError:
        return "unreachable"


@router.get("/environments")
def environments(session: Session = Depends(get_session)):
    rows = session.exec(select(Environment)).all()
    rows.sort(key=lambda e: _ENV_ORDER.get(e.name, 99))
    return {
        "environments": [
            {"name": e.name, "version": e.version, "previousVersion": e.previous_version,
             "health": health_of(e.url), "url": e.url}
            for e in rows
        ]
    }


def _deployment_out(row: DeploymentRecord) -> dict:
    return {
        "id": row.id,
        "repo": row.repo,
        "env": row.environment,
        "action": row.action,
        "ref": row.ref,
        "version": row.version,
        "status": row.status,
        "actor": row.actor,
        "detail": row.detail,
        "createdAt": row.created_at.isoformat(),
    }


@router.get("/history")
def history(repo: str = "", limit: int = 30, session: Session = Depends(get_session)):
    """Persisted promotion/rollback history (optionally scoped to a repo)."""
    stmt = select(DeploymentRecord)
    if repo:
        stmt = stmt.where(DeploymentRecord.repo == repo)
    stmt = stmt.order_by(DeploymentRecord.created_at.desc()).limit(max(1, min(limit, 200)))
    return [_deployment_out(row) for row in session.exec(stmt).all()]


class PromoteBody(BaseModel):
    env: str
    repo: str
    version: str = ""
    ref: str = ""


class RollbackBody(BaseModel):
    env: str
    repo: str
    ref: str = ""


def _pending(action: str, env: str, repo: str, version: str, ref: str) -> dict:
    if not repo:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    payload = {"action": action, "env": env, "repo": repo, "version": version, "ref": ref}
    approval = approval_mod.create("devops", "deploy", payload)
    audit.log(
        "approval_created",
        "devops",
        "deploy",
        {"action": action, "env": env, "repo": repo, "approval": approval.id},
    )
    return {"status": "pending", "approvalId": approval.id, "env": env, "repo": repo, "version": version}


@router.post("/promote")
def promote(body: PromoteBody):
    return _pending("promote", body.env, body.repo, body.version, body.ref)


@router.post("/rollback")
def rollback(body: RollbackBody):
    return _pending("rollback", body.env, body.repo, "", body.ref)


async def execute_approval(payload: dict) -> dict:
    """Create the real GitHub deployment for an approved promote/rollback."""
    action = payload.get("action", "promote")
    env_name = payload.get("env", "production")
    repo = payload.get("repo", "")
    ref = payload.get("ref") or ""
    version = payload.get("version") or ""

    if not repo:
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "DEPLOY_REPO_REQUIRED", "message": "approval has no repository"}},
        )

    with Session(engine) as session:
        env = session.get(Environment, env_name)

    if not ref:
        try:
            info = await github_app.get_repo(repo)
            ref = info.get("default_branch") or "main"
        except (httpx.HTTPError, GitHubNotConfigured) as exc:
            raise github_error(exc) from exc

    try:
        deployment = await github_app.create_deployment(
            repo, ref, env_name, description=f"DevSLM {action} of {version or ref}"
        )
        await github_app.create_deployment_status(
            repo,
            deployment.get("id"),
            "success",
            description=f"DevSLM {action} approved",
            environment_url=(env.url if env else ""),
        )
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc

    with Session(engine) as session:
        row = session.get(Environment, env_name)
        if row is not None:
            new_version = version or ref
            if action == "rollback" and row.previous_version:
                new_version = row.previous_version
            row.previous_version = row.version
            row.version = new_version
            row.updated_at = utcnow()
            session.add(row)
            session.commit()
        record = DeploymentRecord(
            repo=repo,
            environment=env_name,
            action=action,
            ref=ref,
            version=version or ref,
            status="deployed",
            actor=payload.get("actor", ""),
            detail=f"GitHub deployment {deployment.get('id')}",
        )
        session.add(record)
        session.commit()
        session.refresh(record)

    return {
        "status": "deployed",
        "action": action,
        "env": env_name,
        "repo": repo,
        "ref": ref,
        "deploymentId": deployment.get("id"),
        "version": version or ref,
        "recordId": record.id,
    }


def apply_promotion(session: Session, env_name: str, version: str) -> None:
    """Legacy helper retained for callers that only update display state."""
    env = session.get(Environment, env_name)
    if env is None:
        return
    env.previous_version = env.version
    env.version = version
    env.updated_at = utcnow()
    session.add(env)
    session.commit()


def parse_payload(raw: str) -> dict:
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
