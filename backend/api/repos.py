"""Repository, tree, file and pull-request routes.

In mock-token mode the repo and PR lists come from seeded DB rows; with a real
token they are synced from GitHub. Tree / file contents / diff go through the
GitHub App integration, which returns fixtures or calls the live REST API.
"""

from __future__ import annotations

from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from config import settings
from db.models import PullRequest, Repository
from db.session import get_session
from integrations import github_app

router = APIRouter(prefix="/api/repos", tags=["repos"])


def _github_error(exc: httpx.HTTPStatusError) -> HTTPException:
    return HTTPException(
        status_code=502,
        detail={"error": {"code": "GITHUB_ERROR", "message": f"GitHub request failed ({exc.response.status_code})"}},
    )


def _repo_payload(r: Repository, private: bool = False) -> dict:
    """GitHub REST shape plus the UI-friendly aliases the screens use."""
    return {
        "id": r.id,
        "name": r.name,
        "full_name": f"{r.owner}/{r.name}",
        "owner": {"login": r.owner, "id": r.id, "type": "Organization"},
        "default_branch": r.default_branch,
        "private": private,
        # UI convenience aliases
        "fullName": f"{r.owner}/{r.name}",
        "defaultBranch": r.default_branch,
        "autoDebug": r.auto_debug,
    }


async def _sync_live_repos(session: Session) -> list[tuple[Repository, bool]]:
    try:
        live = await github_app.list_repos()
    except httpx.HTTPStatusError as exc:
        raise _github_error(exc) from exc

    rows = []
    for item in live:
        full_name = item.get("full_name", "")
        if "/" not in full_name:
            continue
        owner, name = full_name.split("/", 1)
        row = session.exec(
            select(Repository).where(Repository.owner == owner, Repository.name == name)
        ).first()
        if row is None:
            row = Repository(
                owner=owner,
                name=name,
                default_branch=item.get("default_branch") or "main",
            )
            session.add(row)
        else:
            row.default_branch = item.get("default_branch") or row.default_branch
        rows.append((row, bool(item.get("private"))))
    session.commit()
    for row, _ in rows:
        session.refresh(row)
    return sorted(rows, key=lambda pair: pair[1])


@router.get("")
async def list_repos(session: Session = Depends(get_session)):
    """Repos in the GitHub REST shape (`full_name`, `owner.login`, `default_branch`).

    In mock-token mode this reads the seeded DB rows; with a real token it reads
    the authenticated user's repos from GitHub and syncs them into the DB so the
    tree/file/PR routes keep working by `repo_id`.
    """
    if settings.github_mock:
        return [_repo_payload(r) for r in session.exec(select(Repository)).all()]
    return [_repo_payload(r, private) for r, private in await _sync_live_repos(session)]


@router.post("/connect")
def connect(session: Session = Depends(get_session)):
    """Seed mock repos for a brand-new user (empty-state CTA)."""
    from db.seed import seed_all

    seed_all()
    return {"connected": True, "repos": session.exec(select(Repository)).all().__len__()}


@router.get("/{repo_id}/tree")
async def tree(repo_id: int, ref: str = "main", session: Session = Depends(get_session)):
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    if not settings.github_mock:
        ref = repo.default_branch or ref
    try:
        return await github_app.get_tree(f"{repo.owner}/{repo.name}", ref, repo.name)
    except httpx.HTTPStatusError as exc:
        raise _github_error(exc) from exc


@router.get("/{repo_id}/files/{path:path}")
async def file_content(repo_id: int, path: str, session: Session = Depends(get_session)):
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    try:
        content = await github_app.get_file(f"{repo.owner}/{repo.name}", path)
    except httpx.HTTPStatusError as exc:
        raise _github_error(exc) from exc
    if content is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "FILE_NOT_FOUND", "message": path}})
    return {"path": path, "content": content}


async def _sync_live_pulls(session: Session, repo: Repository, limit: int) -> list[PullRequest]:
    try:
        live = await github_app.list_pulls(f"{repo.owner}/{repo.name}", limit)
    except httpx.HTTPStatusError as exc:
        raise _github_error(exc) from exc

    rows = []
    for item in live:
        number = item.get("number")
        if number is None:
            continue
        row = session.exec(
            select(PullRequest).where(PullRequest.repo_id == repo.id, PullRequest.number == number)
        ).first()
        if row is None:
            row = PullRequest(repo_id=repo.id, number=number)
            session.add(row)
        row.title = item.get("title", "")
        row.author = (item.get("user") or {}).get("login", "")
        row.state = item.get("state", "open")
        row.severity = "info"
        row.files_changed = item.get("changed_files", 0)
        row.additions = item.get("additions", 0)
        row.deletions = item.get("deletions", 0)
        created_at = item.get("created_at")
        if created_at:
            row.created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        rows.append(row)
    session.commit()
    for row in rows:
        session.refresh(row)
    return sorted(rows, key=lambda r: r.created_at, reverse=True)[:limit]


@router.get("/{repo_id}/pulls")
async def pulls(repo_id: int, limit: int = 5, session: Session = Depends(get_session)):
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    if settings.github_mock:
        rows = session.exec(
            select(PullRequest)
            .where(PullRequest.repo_id == repo_id)
            .order_by(PullRequest.created_at.desc())
            .limit(limit)
        ).all()
    else:
        rows = await _sync_live_pulls(session, repo, limit)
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
async def pull_diff(repo_id: int, pr: int, session: Session = Depends(get_session)):
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    try:
        diff = await github_app.get_pull_diff(f"{repo.owner}/{repo.name}", pr)
    except httpx.HTTPStatusError as exc:
        raise _github_error(exc) from exc
    return {"pr": pr, "diff": diff}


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
