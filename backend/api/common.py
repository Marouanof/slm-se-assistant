"""Shared API helpers for live GitHub-backed routes.

These helpers keep the HTTP mapping of integration failures consistent: a missing
token is a 503 (the integration is not configured), a GitHub error response is a
502 carrying GitHub's own message, and a missing row is a 404. Nothing here
fabricates data.
"""

from __future__ import annotations

import httpx
from fastapi import HTTPException
from sqlmodel import Session, select

from db.models import Repository
from integrations import github_app


def require_github() -> None:
    if not github_app.has_token():
        raise HTTPException(
            status_code=503,
            detail={"error": {"code": "GITHUB_NOT_CONFIGURED", "message": "GITHUB_TOKEN is not configured"}},
        )


def github_error(exc: Exception) -> HTTPException:
    if isinstance(exc, github_app.GitHubNotConfigured):
        return HTTPException(
            status_code=503,
            detail={"error": {"code": "GITHUB_NOT_CONFIGURED", "message": str(exc)}},
        )
    if isinstance(exc, httpx.HTTPStatusError):
        message = f"GitHub request failed ({exc.response.status_code})"
        try:
            upstream = exc.response.json().get("message")
            if upstream:
                message = f"{message}: {upstream}"
        except ValueError:
            pass
        return HTTPException(status_code=502, detail={"error": {"code": "GITHUB_ERROR", "message": message}})
    if isinstance(exc, httpx.TransportError):
        # DNS failure / connect or read timeout — GitHub itself never answered.
        # Surfaced as a 503 (integration unavailable) rather than a 500 so the UI
        # can show "GitHub unreachable" instead of an opaque server error.
        return HTTPException(
            status_code=503,
            detail={"error": {"code": "GITHUB_UNREACHABLE", "message": f"Could not reach GitHub: {exc}"}},
        )
    return HTTPException(status_code=502, detail={"error": {"code": "GITHUB_ERROR", "message": str(exc)}})


def severity_counts(issues: list[dict]) -> dict:
    """Bucket issues by severity, ignoring anything that is not info/warning/critical."""
    counts = {"critical": 0, "warning": 0, "info": 0}
    for issue in issues:
        severity = str(issue.get("severity", "info"))
        counts[severity if severity in counts else "info"] += 1
    return counts


def repo_row(session: Session, full_name: str | None) -> Repository | None:
    if not full_name or "/" not in full_name:
        return None
    owner, name = full_name.split("/", 1)
    return session.exec(
        select(Repository).where(Repository.owner == owner, Repository.name == name)
    ).first()


def require_repo(session: Session, full_name: str | None) -> Repository:
    if not full_name:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    row = repo_row(session, full_name)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "REPO_NOT_FOUND", "message": full_name}},
        )
    return row


def repo_identity(session: Session, repo: str | None) -> str:
    """Canonical `owner/name` for a repository, creating the row if GitHub knows it."""
    if not repo:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    row = repo_row(session, repo)
    if row is None:
        owner, _, name = repo.partition("/")
        if not owner or not name:
            raise HTTPException(status_code=400, detail={"error": {"code": "BAD_REPO", "message": repo}})
        row = Repository(owner=owner, name=name)
        session.add(row)
        session.commit()
        session.refresh(row)
    return f"{row.owner}/{row.name}"
