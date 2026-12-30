"""Repository, tree, file and pull-request routes backed by live GitHub."""

from __future__ import annotations

import re
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from db.models import Finding, PullRequest, Repository
from db.session import get_session
from integrations import github_app
from security import audit

router = APIRouter(prefix="/api/repos", tags=["repos"])


def _github_error(exc: httpx.HTTPError) -> HTTPException:
    if isinstance(exc, httpx.HTTPStatusError):
        detail = f"GitHub request failed ({exc.response.status_code})"
        try:
            message = exc.response.json().get("message")
            if message:
                detail = f"{detail}: {message}"
        except ValueError:
            pass
        return HTTPException(status_code=502, detail={"error": {"code": "GITHUB_ERROR", "message": detail}})
    # Transport failure (DNS/connect/read timeout): GitHub never answered.
    return HTTPException(
        status_code=503,
        detail={"error": {"code": "GITHUB_UNREACHABLE", "message": f"Could not reach GitHub: {exc}"}},
    )


def _unavailable(exc: Exception) -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={"error": {"code": "GITHUB_NOT_CONFIGURED", "message": str(exc)}},
    )


def _severity_from_labels(labels: list[dict] | None) -> str:
    names = " ".join((label.get("name") or "").lower() for label in (labels or []))
    if any(word in names for word in ("security", "critical", "vulnerability")):
        return "critical"
    if any(word in names for word in ("bug", "fix", "regression")):
        return "warning"
    return "info"


def _repo_payload(r: Repository, private: bool = False) -> dict:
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


def get_repo_row(session: Session, full_name: str) -> Repository | None:
    owner, _, name = full_name.partition("/")
    if not owner or not name:
        return None
    return session.exec(
        select(Repository).where(Repository.owner == owner, Repository.name == name)
    ).first()


async def _sync_live_repos(
    session: Session,
    *,
    tolerate_outage: bool = False,
    force: bool = False,
) -> list[tuple[Repository, bool]]:
    if not github_app.has_token():
        raise _unavailable(github_app.GitHubNotConfigured("GITHUB_TOKEN is not configured"))
    try:
        live = await github_app.list_repos(force=True) if force else await github_app.list_repos()
    except github_app.GitHubNotConfigured as exc:
        raise _unavailable(exc) from exc
    except httpx.TransportError as exc:
        if not tolerate_outage:
            raise _github_error(exc) from exc
        # GitHub is temporarily unreachable (transient DNS/connect failure).
        # Serve the repositories already cached in the DB so the app remains
        # usable instead of failing the repo selector for every screen.
        cached = session.exec(select(Repository)).all()
        return sorted(((row, False) for row in cached), key=lambda pair: pair[0].id or 0)
    except httpx.HTTPError as exc:
        raise _github_error(exc) from exc

    def _key(owner: str, name: str) -> tuple[str, str]:
        # GitHub owner/name matching is case-insensitive; keying on the exact
        # casing could cache the same repository twice.
        return (owner.lower(), name.lower())

    existing_map: dict[tuple[str, str], Repository] = {}
    duplicate_rows: list[Repository] = []
    for cached in session.exec(select(Repository)).all():
        key = _key(cached.owner, cached.name)
        if key in existing_map:
            duplicate_rows.append(cached)
        else:
            existing_map[key] = cached

    rows: list[tuple[Repository, bool]] = []
    dirty = False
    live_keys: set[tuple[str, str]] = set()
    for item in live:
        full_name = item.get("full_name", "")
        if "/" not in full_name:
            continue
        owner, name = full_name.split("/", 1)
        default_branch = item.get("default_branch") or "main"
        key = _key(owner, name)
        live_keys.add(key)
        row = existing_map.get(key)
        if row is None:
            row = Repository(owner=owner, name=name, default_branch=default_branch)
            session.add(row)
            existing_map[key] = row
            dirty = True
        elif row.default_branch != default_branch:
            row.default_branch = default_branch
            session.add(row)
            dirty = True
        rows.append((row, bool(item.get("private"))))

    # Prune cached rows GitHub no longer returns (deleted, renamed, transferred,
    # or no longer accessible to the configured token). Without this the rows
    # linger in the persistent pgdata volume forever and the dashboard counts
    # them (metrics counts Repository rows) even though /api/repos only ever
    # returns the live set — e.g. "8 repositories" for 3 real ones. Findings
    # and pull requests hang off the repository by FK, so delete children first;
    # string-keyed history (reviews, scans, suites, CI runs) is retained.
    stale_rows = duplicate_rows + [
        row for key, row in existing_map.items() if key not in live_keys
    ]
    if stale_rows:
        stale_ids = [row.id for row in stale_rows if row.id is not None]
        stale_prs = (
            session.exec(select(PullRequest).where(PullRequest.repo_id.in_(stale_ids))).all()
            if stale_ids
            else []
        )
        stale_pr_ids = [pr.id for pr in stale_prs if pr.id is not None]
        if stale_pr_ids:
            for finding in session.exec(
                select(Finding).where(Finding.pr_id.in_(stale_pr_ids))
            ).all():
                session.delete(finding)
        for pr in stale_prs:
            session.delete(pr)
        for row in stale_rows:
            session.delete(row)
        dirty = True
    if dirty:
        session.flush()
        ids_and_flags = [(row.id, private) for row, private in rows if row.id is not None]
        session.commit()
        id_map = {
            r.id: r
            for r in session.exec(
                select(Repository).where(Repository.id.in_([i for i, _ in ids_and_flags]))
            ).all()
        } if ids_and_flags else {}
        rows = [(id_map[rid], priv) for rid, priv in ids_and_flags if rid in id_map]
    return sorted(rows, key=lambda pair: pair[1])


@router.get("")
async def list_repos(session: Session = Depends(get_session)):
    """Live repositories for the authenticated GitHub user.

    Falls back to the cached rows when GitHub is temporarily unreachable so the
    repo selector keeps working during a transient outage.
    """
    return [_repo_payload(r, private) for r, private in await _sync_live_repos(session, tolerate_outage=True)]


@router.get("/{repo_id}/branches")
async def branches(repo_id: int, session: Session = Depends(get_session)):
    """Live branch list for the Code Analysis branch selector."""
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    try:
        live = await github_app.list_branches(f"{repo.owner}/{repo.name}")
    except github_app.GitHubNotConfigured as exc:
        raise _unavailable(exc) from exc
    except httpx.HTTPError as exc:
        raise _github_error(exc) from exc
    default = repo.default_branch or "main"
    out = [
        {**b, "default": b["name"] == default}
        for b in live
        if b.get("name")
    ]
    # The default branch must always be selectable, even if the live list
    # somehow omits it.
    if not any(b["name"] == default for b in out):
        out.insert(0, {"name": default, "sha": "", "protected": False, "default": True})
    return out


@router.post("/connect")
async def connect(session: Session = Depends(get_session)):
    """Import the authenticated user's repositories from GitHub (no seeding)."""
    rows = await _sync_live_repos(session, force=True)
    try:
        from integrations import github_secrets

        github_secrets.set_setting(
            session, github_secrets.KEY_LAST_SYNC, datetime.now(timezone.utc).isoformat()
        )
        session.commit()
    except Exception:
        pass
    return {"connected": True, "repos": len(rows)}


@router.get("/{repo_id}/tree")
async def tree(repo_id: int, ref: str | None = None, session: Session = Depends(get_session)):
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    ref = ref or repo.default_branch or "main"
    try:
        return await github_app.get_tree(f"{repo.owner}/{repo.name}", ref, repo.name)
    except github_app.GitHubNotConfigured as exc:
        raise _unavailable(exc) from exc
    except httpx.HTTPError as exc:
        raise _github_error(exc) from exc


@router.get("/{repo_id}/files/{path:path}")
async def file_content(
    repo_id: int, path: str, ref: str | None = None, session: Session = Depends(get_session)
):
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    try:
        content = await github_app.get_file(f"{repo.owner}/{repo.name}", path, ref=ref)
    except github_app.GitHubNotConfigured as exc:
        raise _unavailable(exc) from exc
    except httpx.HTTPError as exc:
        raise _github_error(exc) from exc
    if content is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "FILE_NOT_FOUND", "message": path}})
    return {"path": path, "content": content}


class WriteFileBody(BaseModel):
    content: str
    branch: str | None = None
    # Branch the edit branch is created from when it does not exist yet.
    # The Code Analysis screen sends the branch currently selected in the UI,
    # so edits made while viewing a non-default branch build on that branch.
    base_branch: str | None = None
    message: str | None = None


MAX_WRITE_CHARS = 1_000_000


@router.put("/{repo_id}/files/{path:path}")
async def write_file(
    repo_id: int,
    path: str,
    body: WriteFileBody,
    session: Session = Depends(get_session),
):
    """Write mode: commit edited file content to a DevSLM edit branch.

    Nothing is pushed to the default branch directly; the change lands on
    ``devslm/edit/<path-slug>`` (created from ``base_branch`` — the branch
    selected in Code Analysis, defaulting to the repo default branch — if
    needed), mirroring how generated tests are committed.
    """
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
    if len(body.content) > MAX_WRITE_CHARS:
        raise HTTPException(
            status_code=413,
            detail={"error": {"code": "FILE_TOO_LARGE", "message": f"max {MAX_WRITE_CHARS} characters"}},
        )
    full_name = f"{repo.owner}/{repo.name}"
    slug = re.sub(r"[^A-Za-z0-9._-]", "-", path).strip("-/")
    branch = body.branch or f"devslm/edit/{slug}"
    message = body.message or f"edit: update {path} via DevSLM Code Analysis"
    try:
        result = await github_app.commit_file(
            full_name,
            path,
            body.content,
            branch,
            message,
            base_branch=body.base_branch or repo.default_branch or None,
        )
    except github_app.GitHubNotConfigured as exc:
        raise _unavailable(exc) from exc
    except httpx.HTTPError as exc:
        raise _github_error(exc) from exc
    audit.log(
        "file_written",
        "code-analysis",
        "put_file",
        {"repo": full_name, "path": path, "branch": branch, "sha": result.get("sha", "")},
    )
    return {"path": path, "repo": full_name, **result}


async def _sync_live_pulls(session: Session, repo: Repository, limit: int) -> list[PullRequest]:
    try:
        live = await github_app.list_pulls(f"{repo.owner}/{repo.name}", limit)
    except github_app.GitHubNotConfigured as exc:
        raise _unavailable(exc) from exc
    except httpx.HTTPError as exc:
        raise _github_error(exc) from exc

    existing_map = {
        p.number: p for p in session.exec(select(PullRequest).where(PullRequest.repo_id == repo.id)).all()
    }
    rows: list[PullRequest] = []
    for item in live:
        number = item.get("number")
        if number is None:
            continue
        row = existing_map.get(number)
        if row is None:
            row = PullRequest(repo_id=repo.id, number=number, title="", author="")
            session.add(row)
            existing_map[number] = row
        row.title = item.get("title", "")
        row.author = (item.get("user") or {}).get("login", "")
        row.state = item.get("state", "open")
        row.severity = _severity_from_labels(item.get("labels"))
        row.files_changed = int(item.get("changed_files") or 0)
        row.additions = int(item.get("additions") or 0)
        row.deletions = int(item.get("deletions") or 0)
        created_at = item.get("created_at")
        if created_at:
            row.created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        rows.append(row)
    session.flush()
    payload_rows = sorted(rows, key=lambda r: r.created_at, reverse=True)[:limit]
    # Read attributes before commit expires ORM instances.
    result_ids = [r.id for r in payload_rows]
    session.commit()
    id_map = {r.id: r for r in session.exec(select(PullRequest).where(PullRequest.id.in_(result_ids))).all()} if result_ids else {}
    return [id_map[rid] for rid in result_ids if rid in id_map]


@router.get("/{repo_id}/pulls")
async def pulls(repo_id: int, limit: int = 5, session: Session = Depends(get_session)):
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REPO_NOT_FOUND"}})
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
    except github_app.GitHubNotConfigured as exc:
        raise _unavailable(exc) from exc
    except httpx.HTTPError as exc:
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
