"""GitHub REST integration.

Every function here talks to the live GitHub API with the configured token.
There is no fixture / mock mode: a missing token raises a clear error so the UI
can show an integration failure instead of fabricated data.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import time
import weakref

import httpx

from config import settings

GITHUB_API = "https://api.github.com"
DEFAULT_TIMEOUT = httpx.Timeout(connect=4.0, read=15.0, write=20.0, pool=5.0)
_POOL_LIMITS = httpx.Limits(max_keepalive_connections=16, max_connections=32, keepalive_expiry=60.0)

# Short-TTL in-memory cache keyed by (token_fingerprint, cache_key). Prevents
# redundant round-trips to api.github.com when navigating across screens or
# switching back to recently viewed files; invalidated on writes & token changes.
_CACHE: dict[tuple[str, str], tuple[float, object]] = {}
_CACHE_MAX_ENTRIES = 512

# One persistent pooled AsyncClient per running event loop so consecutive
# GitHub calls reuse warm TLS connections instead of handshaking every time.
_LOOP_CLIENTS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, _RetryClient]" = weakref.WeakKeyDictionary()


def clear_cache(repo: str | None = None) -> None:
    """Clear all cached GitHub responses, or only entries matching ``repo``."""
    if repo is None:
        _CACHE.clear()
        return
    needle = f":{repo}"
    for key in [k for k in _CACHE if needle in k[1]]:
        _CACHE.pop(key, None)


def _token_fingerprint() -> str:
    token = resolved_github_token()
    if not token:
        return "none"
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]


def _cache_get(key: str):
    entry = _CACHE.get((_token_fingerprint(), key))
    if entry is None:
        return None, False
    expires_at, value = entry
    if time.monotonic() >= expires_at:
        _CACHE.pop((_token_fingerprint(), key), None)
        return None, False
    return value, True


def _cache_set(key: str, value: object, ttl: float) -> None:
    if len(_CACHE) >= _CACHE_MAX_ENTRIES:
        now = time.monotonic()
        expired = [k for k, (exp, _) in _CACHE.items() if now >= exp]
        for k in expired:
            _CACHE.pop(k, None)
        if len(_CACHE) >= _CACHE_MAX_ENTRIES:
            oldest_key = min(_CACHE, key=lambda k: _CACHE[k][0])
            _CACHE.pop(oldest_key, None)
    _CACHE[(_token_fingerprint(), key)] = (time.monotonic() + ttl, value)


class GitHubNotConfigured(RuntimeError):
    """Raised when no real GitHub token is configured."""


class GitHubTokenInvalid(RuntimeError):
    """Raised when GitHub rejects a presented token during validation."""


# Runtime secrets connected from the Settings UI. Loaded from the encrypted
# Setting rows at startup (see integrations/github_secrets.py) and updated on
# connect/disconnect; ``None`` means "fall back to the environment variable".
_RUNTIME_TOKEN: str | None = None
_RUNTIME_WEBHOOK_SECRET: str | None = None


def set_runtime_github_token(value: str | None) -> None:
    global _RUNTIME_TOKEN
    _RUNTIME_TOKEN = value or None
    clear_cache()


def set_runtime_webhook_secret(value: str | None) -> None:
    global _RUNTIME_WEBHOOK_SECRET
    _RUNTIME_WEBHOOK_SECRET = value or None


def resolved_github_token() -> str:
    return _RUNTIME_TOKEN or settings.github_token


def resolved_webhook_secret() -> str:
    return _RUNTIME_WEBHOOK_SECRET or settings.github_webhook_secret


def has_token() -> bool:
    return bool(resolved_github_token())


def _headers(accept: str = "application/vnd.github+json") -> dict:
    token = resolved_github_token()
    if not token:
        raise GitHubNotConfigured("GITHUB_TOKEN is not configured")
    return {
        "Authorization": f"token {token}",
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
    }


class _RetryClient(httpx.AsyncClient):
    """AsyncClient that retries connection-level failures (e.g. transient DNS).

    Docker's embedded resolver occasionally fails an external lookup with
    ``No address associated with hostname`` before any request reaches GitHub;
    retrying a connect error cannot duplicate a write because nothing was sent.
    """

    async def send(self, request, **kwargs):  # type: ignore[override]
        last_exc: Exception | None = None
        for attempt in range(6):
            try:
                return await super().send(request, **kwargs)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                last_exc = exc
                if attempt < 5:
                    await asyncio.sleep(min(0.35 * (2 ** attempt), 3.0))
        assert last_exc is not None
        raise last_exc


def _client() -> httpx.AsyncClient:
    # Shared pooled client: callers must NEVER use `async with _client()` —
    # exiting the block closes the singleton and concurrent requests then
    # fail with "Cannot open a client instance more than once".
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return _RetryClient(timeout=DEFAULT_TIMEOUT, limits=_POOL_LIMITS, follow_redirects=True)
    client = _LOOP_CLIENTS.get(loop)
    if client is None or client.is_closed:
        client = _RetryClient(timeout=DEFAULT_TIMEOUT, limits=_POOL_LIMITS, follow_redirects=True)
        _LOOP_CLIENTS[loop] = client
    return client


def verify_webhook_signature(body: bytes, signature: str) -> bool:
    """HMAC-SHA256 verification using the webhook secret (not the PAT)."""
    secret = resolved_webhook_secret()
    if not signature or not secret:
        return False
    mac = hmac.new(secret.encode(), body, hashlib.sha256)
    expected = "sha256=" + mac.hexdigest()
    return hmac.compare_digest(expected, signature)


async def validate_token(token: str) -> dict:
    """Validate a candidate PAT against ``GET /user``.

    Returns ``{"login": ..., "scopes": [...]}``; raises :class:`GitHubTokenInvalid`
    when GitHub rejects the token (401).
    """
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    client = _client()
    resp = await client.get(f"{GITHUB_API}/user", headers=headers)
    if resp.status_code == 401:
        raise GitHubTokenInvalid("GitHub rejected this token (401)")
    resp.raise_for_status()
    scopes = [s.strip() for s in resp.headers.get("x-oauth-scopes", "").split(",") if s.strip()]
    return {"login": resp.json().get("login", ""), "scopes": scopes}


def parse_workflow_run(payload: dict) -> dict:
    run = payload.get("workflow_run", payload)
    repo = payload.get("repository", {}) or {}
    return {
        "id": run.get("id"),
        "repo": repo.get("full_name", ""),
        "name": run.get("name", "CI"),
        "status": run.get("status", "completed"),
        "conclusion": run.get("conclusion", "success"),
        "branch": run.get("head_branch", "main"),
        "sha": (run.get("head_sha") or "")[:12],
        "url": run.get("html_url", ""),
    }


# --------------------------------------------------------------------------------------
# Repositories / files
# --------------------------------------------------------------------------------------


async def list_repos(*, force: bool = False) -> list[dict]:
    cache_key = "list_repos"
    if not force:
        cached, hit = _cache_get(cache_key)
        if hit:
            return cached  # type: ignore[return-value]
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/user/repos",
        headers=_headers(),
        params={"per_page": 100, "sort": "updated", "affiliation": "owner,collaborator,organization_member"},
    )
    resp.raise_for_status()
    data = resp.json()
    _cache_set(cache_key, data, ttl=60.0)
    return data


async def get_repo(repo: str) -> dict:
    cache_key = f"get_repo:{repo}"
    cached, hit = _cache_get(cache_key)
    if hit:
        return cached  # type: ignore[return-value]
    client = _client()
    resp = await client.get(f"{GITHUB_API}/repos/{repo}", headers=_headers())
    resp.raise_for_status()
    data = resp.json()
    _cache_set(cache_key, data, ttl=120.0)
    return data


async def list_branches(repo: str, *, force: bool = False) -> list[dict]:
    """Branch names for the branch selector, normalised to {name, sha, protected}."""
    cache_key = f"list_branches:{repo}"
    if not force:
        cached, hit = _cache_get(cache_key)
        if hit:
            return cached  # type: ignore[return-value]
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/branches",
        headers=_headers(),
        params={"per_page": 100},
    )
    resp.raise_for_status()
    items = resp.json()
    result = [
        {
            "name": item.get("name", ""),
            "sha": (item.get("commit") or {}).get("sha", "")[:12],
            "protected": bool(item.get("protected")),
        }
        for item in items
        if item.get("name")
    ]
    _cache_set(cache_key, result, ttl=60.0)
    return result


async def list_pulls(repo: str, limit: int = 10, state: str = "all", *, force: bool = False) -> list[dict]:
    cache_key = f"list_pulls:{repo}:{state}:{limit}"
    if not force:
        cached, hit = _cache_get(cache_key)
        if hit:
            return cached  # type: ignore[return-value]
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/pulls",
        headers=_headers(),
        params={"state": state, "per_page": limit, "sort": "updated", "direction": "desc"},
    )
    resp.raise_for_status()
    data = resp.json()
    _cache_set(cache_key, data, ttl=30.0)
    return data


async def get_tree(repo: str, ref: str = "main", name: str = "", *, force: bool = False) -> dict:
    """Repository tree in the nested shape the UI expects."""
    cache_key = f"get_tree:{repo}:{ref}:{name}"
    if not force:
        cached, hit = _cache_get(cache_key)
        if hit:
            return cached  # type: ignore[return-value]
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/git/trees/{ref}",
        headers=_headers(),
        params={"recursive": "1"},
    )
    resp.raise_for_status()
    data = resp.json()

    root = {"name": name or repo.split("/")[-1], "type": "dir", "children": []}
    dirs = {"": root}
    for entry in data.get("tree", []):
        path = entry.get("path", "")
        if not path or entry.get("type") == "tree":
            continue
        parts = path.split("/")
        parent = root
        prefix = ""
        for part in parts[:-1]:
            prefix = f"{prefix}/{part}" if prefix else part
            if prefix not in dirs:
                child = {"name": part, "type": "dir", "children": []}
                parent["children"].append(child)
                dirs[prefix] = child
            parent = dirs[prefix]
        parent["children"].append({"name": parts[-1], "type": "file", "path": path})
    _cache_set(cache_key, root, ttl=120.0)
    return root


async def get_file(repo: str, path: str, ref: str | None = None, *, force: bool = False) -> str | None:
    """Decoded file contents, or None when the path does not exist."""
    cache_key = f"get_file:{repo}:{ref or ''}:{path}"
    if not force:
        cached, hit = _cache_get(cache_key)
        if hit:
            return cached  # type: ignore[return-value]
    params = {"ref": ref} if ref else None
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/contents/{path}", headers=_headers(), params=params
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    payload = resp.json()
    if isinstance(payload, list):
        return None
    content = payload.get("content", "")
    decoded = base64.b64decode(content).decode(errors="replace")
    _cache_set(cache_key, decoded, ttl=120.0)
    return decoded


async def get_pull_diff(repo: str, pr: int, *, force: bool = False) -> str:
    cache_key = f"get_pull_diff:{repo}:{pr}"
    if not force:
        cached, hit = _cache_get(cache_key)
        if hit:
            return cached  # type: ignore[return-value]
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/pulls/{pr}",
        headers=_headers("application/vnd.github.v3.diff"),
    )
    resp.raise_for_status()
    text = resp.text
    _cache_set(cache_key, text, ttl=60.0)
    return text


async def compare_branches(repo: str, base: str, head: str, *, force: bool = False) -> dict:
    """Real change set between two branches, without requiring an open PR.

    Returns the unified diff plus the changed-file metadata, so the multi-agent
    workflow can run on a branch the moment it exists (the fix/test flows commit
    to ``devslm/...`` branches but never open a PR).
    """
    cache_key = f"compare_branches:{repo}:{base}:{head}"
    if not force:
        cached, hit = _cache_get(cache_key)
        if hit:
            return cached  # type: ignore[return-value]
    client = _client()
    meta = await client.get(
        f"{GITHUB_API}/repos/{repo}/compare/{base}...{head}",
        headers=_headers(),
    )
    meta.raise_for_status()
    payload = meta.json()
    diff_resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/compare/{base}...{head}",
        headers=_headers("application/vnd.github.v3.diff"),
    )
    diff_resp.raise_for_status()
    files = [
        {
            "filename": f.get("filename", ""),
            "status": f.get("status", ""),
            "additions": int(f.get("additions") or 0),
            "deletions": int(f.get("deletions") or 0),
        }
        for f in payload.get("files", [])
    ]
    result = {
        "diff": diff_resp.text,
        "files": files,
        "aheadBy": int(payload.get("ahead_by") or 0),
        "behindBy": int(payload.get("behind_by") or 0),
        "status": payload.get("status", ""),
    }
    _cache_set(cache_key, result, ttl=60.0)
    return result


# --------------------------------------------------------------------------------------
# Issues / code search (read-only)
# --------------------------------------------------------------------------------------


async def list_issues(repo: str, state: str = "open", limit: int = 20, labels: str = "") -> dict:
    """Issues for a repository, normalised for tool output (PRs filtered out).

    The GitHub issues endpoint also returns pull requests; those entries carry a
    ``pull_request`` key and are excluded so callers get issues only.
    """
    params: dict = {"state": state, "per_page": max(1, min(limit, 100))}
    if labels:
        params["labels"] = labels
    client = _client()
    resp = await client.get(f"{GITHUB_API}/repos/{repo}/issues", headers=_headers(), params=params)
    resp.raise_for_status()
    items = resp.json()
    issues = [
        {
            "number": it.get("number"),
            "title": it.get("title", ""),
            "state": it.get("state", ""),
            "author": (it.get("user") or {}).get("login", ""),
            "labels": [lab.get("name", "") for lab in it.get("labels", [])],
            "comments": it.get("comments", 0),
            "url": it.get("html_url", ""),
        }
        for it in items
        if "pull_request" not in it
    ]
    return {"repo": repo, "state": state, "count": len(issues), "issues": issues, "source": "github"}


async def search_code(repo: str, query: str, limit: int = 10) -> dict:
    """GitHub code search scoped to one repository (text-match fragments included)."""
    if not query.strip():
        return {"repo": repo, "query": query, "count": 0, "matches": [], "source": "github"}
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/search/code",
        headers=_headers("application/vnd.github.text-match+json"),
        params={"q": f"{query} repo:{repo}", "per_page": max(1, min(limit, 50))},
    )
    resp.raise_for_status()
    items = resp.json().get("items", [])
    matches = [
        {
            "path": it.get("path", ""),
            "url": it.get("html_url", ""),
            "fragments": [m.get("fragment", "") for m in (it.get("text_matches") or [])],
        }
        for it in items
    ]
    return {"repo": repo, "query": query, "count": len(matches), "matches": matches, "source": "github"}


# --------------------------------------------------------------------------------------
# Writing back to GitHub (comments / commits)
# --------------------------------------------------------------------------------------


async def create_pr_comment(
    repo: str,
    pr: int,
    body: str,
    path: str | None = None,
    line: int | None = None,
) -> dict:
    """Create a real PR review comment (with an optional inline suggestion)."""
    payload: dict = {"body": body}
    if path and line and line > 0:
        payload.update({"path": path, "line": line, "side": "RIGHT"})
    client = _client()
    resp = await client.post(
        f"{GITHUB_API}/repos/{repo}/pulls/{pr}/comments", headers=_headers(), json=payload
    )
    if resp.status_code >= 400 and path and line:
        # Line may not be part of the diff; retry as a PR conversation comment.
        resp = await client.post(
            f"{GITHUB_API}/repos/{repo}/issues/{pr}/comments", headers=_headers(), json={"body": body}
        )
    resp.raise_for_status()
    return resp.json()


async def _get_default_branch(repo: str) -> str:
    data = await get_repo(repo)
    return data.get("default_branch") or "main"


async def _ensure_branch(client: httpx.AsyncClient, repo: str, branch: str, base_branch: str) -> None:
    """Create `branch` from the head of `base_branch` if it does not exist yet."""
    check = await client.get(f"{GITHUB_API}/repos/{repo}/git/ref/heads/{branch}", headers=_headers())
    if check.status_code == 200:
        return
    base = await client.get(f"{GITHUB_API}/repos/{repo}/git/ref/heads/{base_branch}", headers=_headers())
    base.raise_for_status()
    sha = base.json()["object"]["sha"]
    created = await client.post(
        f"{GITHUB_API}/repos/{repo}/git/refs",
        headers=_headers(),
        json={"ref": f"refs/heads/{branch}", "sha": sha},
    )
    created.raise_for_status()


async def commit_file(
    repo: str,
    path: str,
    content: str,
    branch: str,
    message: str,
    base_branch: str | None = None,
) -> dict:
    """Create/update a file on a branch (creating the branch if needed)."""
    base = base_branch or await _get_default_branch(repo)
    client = _client()
    await _ensure_branch(client, repo, branch, base)

    existing = await client.get(
        f"{GITHUB_API}/repos/{repo}/contents/{path}", headers=_headers(), params={"ref": branch}
    )
    payload: dict = {
        "message": message,
        "content": base64.b64encode(content.encode()).decode(),
        "branch": branch,
    }
    if existing.status_code == 200:
        payload["sha"] = existing.json().get("sha")
    resp = await client.put(f"{GITHUB_API}/repos/{repo}/contents/{path}", headers=_headers(), json=payload)
    resp.raise_for_status()
    clear_cache(repo)
    data = resp.json()
    return {
        "sha": (data.get("commit") or {}).get("sha", "")[:12],
        "branch": branch,
        "path": path,
        "url": (data.get("commit") or {}).get("html_url", ""),
    }


# --------------------------------------------------------------------------------------
# GitHub Actions
# --------------------------------------------------------------------------------------


async def list_workflow_runs(repo: str, limit: int = 20) -> list[dict]:
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/actions/runs",
        headers=_headers(),
        params={"per_page": limit},
    )
    resp.raise_for_status()
    return resp.json().get("workflow_runs", [])


async def get_run_jobs(repo: str, run_id: str | int) -> list[dict]:
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/actions/runs/{run_id}/jobs",
        headers=_headers(),
        params={"per_page": 100},
    )
    resp.raise_for_status()
    return resp.json().get("jobs", [])


async def get_job_logs(repo: str, job_id: str | int) -> str:
    client = _client()
    resp = await client.get(
        f"{GITHUB_API}/repos/{repo}/actions/jobs/{job_id}/logs", headers=_headers()
    )
    if resp.status_code == 404:
        return ""
    resp.raise_for_status()
    return resp.text


async def rerun_workflow_run(repo: str, run_id: str | int) -> None:
    """Re-run a workflow run (all jobs) on GitHub.

    GitHub answers 201 with an empty body on success; a rejected re-run (e.g.
    the run is still in progress) raises so the caller reports the real error
    instead of a fabricated success.
    """
    client = _client()
    resp = await client.post(
        f"{GITHUB_API}/repos/{repo}/actions/runs/{run_id}/rerun", headers=_headers()
    )
    resp.raise_for_status()


# --------------------------------------------------------------------------------------
# Deployments
# --------------------------------------------------------------------------------------


async def create_deployment(
    repo: str, ref: str, environment: str, description: str = "DevSLM promotion"
) -> dict:
    client = _client()
    resp = await client.post(
        f"{GITHUB_API}/repos/{repo}/deployments",
        headers=_headers(),
        json={
            "ref": ref,
            "environment": environment,
            "description": description,
            "auto_merge": False,
            "required_contexts": [],
        },
    )
    resp.raise_for_status()
    return resp.json()


async def create_deployment_status(
    repo: str,
    deployment_id: int,
    state: str,
    description: str = "",
    environment_url: str = "",
) -> dict:
    payload: dict = {"state": state, "description": description}
    if environment_url:
        payload["environment_url"] = environment_url
    client = _client()
    resp = await client.post(
        f"{GITHUB_API}/repos/{repo}/deployments/{deployment_id}/statuses",
        headers=_headers(),
        json=payload,
    )
    resp.raise_for_status()
    return resp.json()


# --------------------------------------------------------------------------------------
# Small helpers used by scans / tests
# --------------------------------------------------------------------------------------


def is_text_path(path: str) -> bool:
    lowered = path.lower()
    binary = (
        ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".gz", ".exe",
        ".dll", ".so", ".dylib", ".woff", ".woff2", ".ttf", ".mp4", ".mp3", ".pyc",
        ".lock",
    )
    return not lowered.endswith(binary)


def flatten_tree(node: dict, acc: list[str] | None = None) -> list[str]:
    acc = acc if acc is not None else []
    if node.get("type") == "file" and node.get("path"):
        acc.append(node["path"])
    for child in node.get("children", []) or []:
        flatten_tree(child, acc)
    return acc


def parse_json(text: str) -> dict | list | None:
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None
