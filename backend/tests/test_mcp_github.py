"""MCP server routes and the GitHub integration helpers."""

from __future__ import annotations

import hashlib
import hmac

import pytest

from config import settings
from integrations import github_app


# --- MCP ---------------------------------------------------------------------------------


def test_mcp_tools_is_allowlist_union(client):
    tools = client.get("/mcp/tools").json()["tools"]
    assert "deploy" in tools
    assert tools == sorted(tools)


def test_mcp_call_executes_allowed_tool(client, monkeypatch):
    async def fake_run(tool, payload):
        return {"tool": tool, "ok": True}

    monkeypatch.setattr("security.sandbox.run", fake_run)
    resp = client.post("/mcp/call", json={"agent_id": "devops", "tool": "read_logs", "args": {}})
    assert resp.status_code == 200
    assert resp.json()["result"]["ok"] is True


def test_mcp_call_denies_disallowed_tool(client):
    resp = client.post("/mcp/call", json={"agent_id": "docs", "tool": "deploy", "args": {}})
    assert resp.status_code == 403
    assert resp.json()["detail"]["error"]["code"] == "TOOL_BLOCKED"


# --- GitHub integration ------------------------------------------------------------------


def test_verify_webhook_signature_uses_webhook_secret():
    body = b'{"action":"completed"}'
    signature = "sha256=" + hmac.new(
        settings.github_webhook_secret.encode(), body, hashlib.sha256
    ).hexdigest()
    assert github_app.verify_webhook_signature(body, signature) is True
    assert github_app.verify_webhook_signature(body, "sha256=deadbeef") is False
    assert github_app.verify_webhook_signature(body, "") is False


def test_parse_workflow_run():
    parsed = github_app.parse_workflow_run({
        "repository": {"full_name": "octo/demo"},
        "workflow_run": {
            "id": 5, "name": "ci", "status": "completed", "conclusion": "success",
            "head_branch": "main", "head_sha": "abcdef1234567890", "html_url": "https://x",
        },
    })
    assert parsed["id"] == 5
    assert parsed["repo"] == "octo/demo"
    assert parsed["branch"] == "main"
    assert len(parsed["sha"]) == 12


def test_headers_require_a_token(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "")
    with pytest.raises(github_app.GitHubNotConfigured):
        github_app._headers()


def test_tree_helpers():
    tree = {
        "type": "dir",
        "children": [
            {"type": "file", "path": "src/app.py"},
            {"type": "file", "path": "logo.png"},
        ],
    }
    assert github_app.flatten_tree(tree) == ["src/app.py", "logo.png"]
    assert github_app.is_text_path("src/app.py") is True
    assert github_app.is_text_path("logo.png") is False
