"""Deployment routes. Promote creates a pending Approval that the Security screen
resolves — this is the end-to-end demo thread. Environment health is a real HTTP
probe against each environment's url.
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from db.models import Environment, utcnow
from db.session import get_session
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
            {"name": e.name, "version": e.version, "health": health_of(e.url)} for e in rows
        ]
    }


class PromoteBody(BaseModel):
    env: str
    version: str


@router.post("/promote")
def promote(body: PromoteBody, session: Session = Depends(get_session)):
    approval = approval_mod.create("devops", "deploy", {"env": body.env, "version": body.version})
    audit.log("approval_created", "devops", "deploy", {"env": body.env, "version": body.version, "approval": approval.id})
    return {"status": "pending", "approvalId": approval.id, "env": body.env, "version": body.version}


class RollbackBody(BaseModel):
    env: str


@router.post("/rollback")
def rollback(body: RollbackBody, session: Session = Depends(get_session)):
    env = session.get(Environment, body.env)
    if env is not None and env.previous_version:
        env.version, env.previous_version = env.previous_version, env.version
        env.updated_at = utcnow()
        session.add(env)
        session.commit()
    audit.log("rollback", "devops", "rollback", {"env": body.env})
    return {"status": "rolled_back", "env": body.env, "version": env.version if env else None}


def apply_promotion(session: Session, env_name: str, version: str) -> None:
    """Called after a Security approval — persists the new environment version."""
    env = session.get(Environment, env_name)
    if env is None:
        return
    env.previous_version = env.version
    env.version = version
    env.updated_at = utcnow()
    session.add(env)
    session.commit()
