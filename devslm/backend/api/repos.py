"""Repository, tree, file and pull-request routes.

Repo list + PR list come from the DB. Tree / file contents / diff come from the
GitHub fixtures (or the live API when a real token is configured).
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from db.models import PullRequest, Repository
from db.session import get_session

router = APIRouter(prefix="/api/repos", tags=["repos"])

FIXTURES = Path(__file__).resolve().parent.parent / "integrations" / "fixtures"


def _fixture(name: str):
    return json.loads((FIXTURES / name).read_text())


@router.get("")
def list_repos(session: Session = Depends(get_session)):
    repos = session.exec(select(Repository)).all()
    return [
        {
            "id": r.id,
            "owner": r.owner,
            "name": r.name,
            "fullName": f"{r.owner}/{r.name}",
            "defaultBranch": r.default_branch,
            "autoDebug": r.auto_debug,
        }
        for r in repos
    ]


@router.post("/connect")
def connect(session: Session = Depends(get_session)):
    """Seed mock repos for a brand-new user (empty-state CTA)."""
    from db.seed import seed_all

    seed_all()
    return {"connected": True, "repos": session.exec(select(Repository)).all().__len__()}


@router.get("/{repo_id}/tree")
def tree(repo_id: int, ref: str = "main"):
    return _fixture("tree.json")


@router.get("/{repo_id}/files/{path:path}")
def file_content(repo_id: int, path: str):
    files = _fixture("files.json")
    if path not in files:
        raise HTTPException(status_code=404, detail={"error": {"code": "FILE_NOT_FOUND", "message": path}})
    return {"path": path, "content": files[path]}


@router.get("/{repo_id}/pulls")
def pulls(repo_id: int, limit: int = 5, session: Session = Depends(get_session)):
    rows = session.exec(
        select(PullRequest)
        .where(PullRequest.repo_id == repo_id)
        .order_by(PullRequest.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": p.id,
            "number": p.number,
            "title": p.title,
            "author": p.author,
            "state": p.state,
            "severity": p.severity,
            "filesChanged": p.files_changed,
            "additions": p.additions,
            "deletions": p.deletions,
        }
        for p in rows
    ]


@router.get("/{repo_id}/pulls/{pr}/diff")
def pull_diff(repo_id: int, pr: int):
    return {"pr": pr, "diff": (FIXTURES / "diff.patch").read_text()}


class AutoDebugBody(BaseModel):
    enabled: bool


@router.put("/{repo_id}/settings/auto-debug")
def set_auto_debug(repo_id: int, body: AutoDebugBody, session: Session = Depends(get_session)):
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    repo.auto_debug = body.enabled
    session.add(repo)
    session.commit()
    return {"id": repo.id, "autoDebug": repo.auto_debug}
