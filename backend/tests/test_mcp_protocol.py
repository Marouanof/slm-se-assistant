"""MCP server: real JSON-RPC protocol over the Streamable HTTP transport.

The protocol logic (``mcp/protocol.py``) and the HTTP transport (``mcp/server.py``)
are exercised end-to-end, including enforcement through the security pipeline.
"""

from __future__ import annotations

import json

from mcp import protocol


def _rpc(client, method, params=None, msg_id=1, headers=None):
    body = {"jsonrpc": "2.0", "id": msg_id, "method": method}
    if params is not None:
        body["params"] = params
    return client.post("/mcp", json=body, headers=headers or {})


def _text(result: dict) -> object:
    return json.loads(result["content"][0]["text"])


def test_mcp_info_advertises_protocol(client):
    info = client.get("/mcp/info").json()
    assert info["protocolVersion"] == protocol.PROTOCOL_VERSION
    assert "streamable-http" in info["transports"]
    assert "stdio" in info["transports"]
    assert info["capabilities"]["tools"] == {"listChanged": False}


def test_mcp_initialize_handshake(client):
    resp = _rpc(client, "initialize", {"protocolVersion": protocol.PROTOCOL_VERSION,
                                       "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
    assert resp.status_code == 200
    result = resp.json()["result"]
    assert result["protocolVersion"] == protocol.PROTOCOL_VERSION
    assert result["serverInfo"]["name"] == "devslm-mcp"
    assert result["capabilities"]["tools"] is not None


def test_mcp_tools_list_has_schemas(client):
    tools = _rpc(client, "tools/list").json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert "run_tests" in names
    # Read-only breadth granted to the scoped client identity.
    assert {"list_issues", "search_docs", "query_db"} <= names
    # The scoped external-client identity excludes the destructive deploy tool.
    assert "deploy" not in names
    for tool in tools:
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"


def test_mcp_tools_call_runs_through_pipeline(client, monkeypatch):
    async def fake_run(tool, payload):
        return {"tool": tool, "ok": True, "sandboxed": True}

    monkeypatch.setattr("security.sandbox.run", fake_run)
    resp = _rpc(client, "tools/call", {"name": "run_tests", "arguments": {"code": "def test_x():\n    assert 1\n"}})
    result = resp.json()["result"]
    assert result["isError"] is False
    assert _text(result)["ok"] is True


def test_mcp_tools_call_blocked_by_allowlist(client):
    resp = _rpc(client, "tools/call", {"name": "deploy", "arguments": {}})
    result = resp.json()["result"]
    # deploy is not in the scoped MCP-client allowlist → pipeline denial, reported
    # as an MCP tool error (isError), never a fabricated success.
    assert result["isError"] is True
    assert "TOOL_BLOCKED" in result["content"][0]["text"]


def test_mcp_agent_header_scopes_allowlist(client):
    tools = _rpc(client, "tools/list", headers={"X-DevSLM-Agent": "devops"}).json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert "read_logs" in names
    assert "read_file" not in names  # devops may not read files


def test_mcp_batch_and_notification(client):
    batch = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
    ]
    resp = client.post("/mcp", json=batch)
    assert resp.status_code == 200
    assert [m["id"] for m in resp.json()] == [1, 2]

    note = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert note.status_code == 202


def test_mcp_parse_error(client):
    resp = client.post("/mcp", content=b"{not json", headers={"Content-Type": "application/json"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == protocol.PARSE_ERROR


def test_mcp_unknown_method(client):
    resp = _rpc(client, "does/not/exist")
    assert resp.json()["error"]["code"] == protocol.METHOD_NOT_FOUND
