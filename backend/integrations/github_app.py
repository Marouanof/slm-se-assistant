"""GitHub App integration.

In dev (`GITHUB_TOKEN=mock`) every call logs and returns deterministic mock data.
With a real token the same functions hit the live GitHub REST API. Nothing here
is required for the app to boot.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from pathlib import Path

import httpx

from config import settings

GITHUB_API = "https://api.github.com"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _fixture(name: str):
    return json.loads((FIXTURES_DIR / name).read_text())


def _api_headers(accept: str = "application/vnd.github+json") -> dict:
    return {"Authorization": f"token {settings.github_token}", "Accept": accept}


def verify_webhook_signature(body: bytes, signature: str) -> bool:
    if not signature:
        return False
    mac = hmac.new(settings.github_token.encode(), body, hashlib.sha256)
    expected = "sha256=" + mac.hexdigest()
    return hmac.compare_digest(expected, signature)


def parse_workflow_run(payload: dict) -> dict:
    run = payload.get("workflow_run", payload)
    return {
        "id": run.get("id"),
        "name": run.get("name", "CI"),
        "status": run.get("status", "completed"),
        "conclusion": run.get("conclusion", "success"),
        "branch": run.get("head_branch", "main"),
        "sha": (run.get("head_sha") or "")[:12],
        "url": run.get("html_url", ""),
    }


async def post_pr_comment(repo: str, pr: int, body: str) -> dict:
    if settings.github_mock:
        print(f"[github:mock] comment on {repo}#{pr}:\n{body}")
        return {"mock": True, "sha": hashlib.sha1(body.encode()).hexdigest()[:12]}
    url = f"{GITHUB_API}/repos/{repo}/issues/{pr}/comments"
    headers = {"Authorization": f"token {settings.github_token}", "Accept": "application/vnd.github+json"}
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(url, headers=headers, json={"body": body})
        resp.raise_for_status()
        return resp.json()


async def list_repos() -> list[dict]:
    if settings.github_mock:
        # Mock-token mode: return fixtures in the exact GitHub REST shape so the
        # `/api/repos` payload is indistinguishable in structure from the live API.
        from db.seed import REPOS

        return [
            {
                "id": i + 1,
                "name": name,
                "full_name": f"{owner}/{name}",
                "owner": {"login": owner, "id": 1, "type": "Organization"},
                "default_branch": "main",
                "private": False,
            }
            for i, (owner, name) in enumerate(REPOS)
        ]
    headers = {"Authorization": f"token {settings.github_token}", "Accept": "application/vnd.github+json"}
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{GITHUB_API}/user/repos", headers=headers, params={"per_page": 50})
        resp.raise_for_status()
        return resp.json()


async def list_pulls(repo: str, limit: int = 5) -> list[dict]:
    """Pull requests from the live GitHub REST API."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{GITHUB_API}/repos/{repo}/pulls",
            headers=_api_headers(),
            params={"state": "all", "per_page": limit, "sort": "updated", "direction": "desc"},
        )
        resp.raise_for_status()
        return resp.json()


async def get_tree(repo: str, ref: str = "main", name: str = "") -> dict:
    """Repository tree in the GitHub shape.

    Mock-token mode returns the fixture rooted at the repo's real name; with a
    real token this hits the live git-trees API.
    """
    if settings.github_mock:
        tree = _fixture("tree.json")
        tree["name"] = name or repo.split("/")[-1]
        tree["ref"] = ref
        return tree
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{GITHUB_API}/repos/{repo}/git/trees/{ref}",
            headers=_api_headers(), params={"recursive": "1"},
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
        parent["children"].append({
            "name": parts[-1],
            "type": "file",
            "path": path,
        })
    return root


async def get_file(repo: str, path: str) -> str | None:
    """Decoded file contents, or None when the path does not exist."""
    if settings.github_mock:
        return _fixture("files.json").get(path)
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{GITHUB_API}/repos/{repo}/contents/{path}", headers=_api_headers())
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        payload = resp.json()
        return base64.b64decode(payload.get("content", "")).decode()


async def get_pull_diff(repo: str, pr: int) -> str:
    """Unified diff for a pull request."""
    if settings.github_mock:
        return (FIXTURES_DIR / "diff.patch").read_text()
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{GITHUB_API}/repos/{repo}/pulls/{pr}", headers=_api_headers("application/vnd.github.v3.diff")
        )
        resp.raise_for_status()
        return resp.text

