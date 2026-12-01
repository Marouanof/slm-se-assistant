"""GitHub App integration.

In dev (`GITHUB_TOKEN=mock`) every call logs and returns deterministic mock data.
With a real token the same functions hit the live GitHub REST API. Nothing here
is required for the app to boot.
"""

from __future__ import annotations

import hashlib
import hmac
import json

import httpx

from config import settings

GITHUB_API = "https://api.github.com"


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
        return []
    headers = {"Authorization": f"token {settings.github_token}", "Accept": "application/vnd.github+json"}
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{GITHUB_API}/user/repos", headers=headers, params={"per_page": 50})
        resp.raise_for_status()
        return resp.json()
