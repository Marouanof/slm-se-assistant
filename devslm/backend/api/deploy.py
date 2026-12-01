"""Deployment routes. Promote creates a pending Approval that the Security screen
resolves — this is the end-to-end demo thread."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from db.models import Approval
from db.session import get_session
from security import approval as approval_mod, audit

router = APIRouter(prefix="/api/deploy", tags=["deploy"])

# In-memory environment versions (mutable during the demo).
ENVIRONMENTS = [
    {"name": "staging", "version": "v1.42.0", "health": "healthy"},
    {"name": "canary", "version": "v1.41.3", "health": "healthy"},
    {"name": "production", "version": "v1.41.0", "health": "degraded"},
]


@router.get("/environments")
def environments():
    return {"environments": ENVIRONMENTS}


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
def rollback(body: RollbackBody):
    for env in ENVIRONMENTS:
        if env["name"] == body.env:
            env["health"] = "rolled-back"
    audit.log("rollback", "devops", "rollback", {"env": body.env})
    return {"status": "rolled_back", "env": body.env}


def apply_promotion(env: str, version: str) -> None:
    """Called after a Security approval — updates the environment version."""
    for e in ENVIRONMENTS:
        if e["name"] == env:
            e["version"] = version
            e["health"] = "healthy"
