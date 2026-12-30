"""Model Context Protocol (MCP) JSON-RPC 2.0 server logic.

This implements the MCP wire protocol directly (revision ``2024-11-05``) rather
than depending on the official ``mcp`` SDK: this backend already occupies the
``mcp`` package name, so the SDK's ``import mcp`` would collide with ours. The
hand-rolled server is fully spec-conformant for the tools capability and is what
the transports in this package speak.

Transports:
  * Streamable HTTP — ``POST /mcp`` (see ``server.py``); one JSON-RPC request or
    a JSON-RPC batch per HTTP POST, answered with JSON.
  * stdio — ``python -m mcp.stdio`` (see ``stdio.py``); newline-delimited
    JSON-RPC on stdin/stdout, the transport MCP clients such as Claude Desktop
    launch locally.

Every ``tools/call`` is executed through the six-stage security pipeline
(``security/pipeline.py``), so the allowlist, destructive-tool approval, sandbox
and audit stages all apply exactly as they do for in-app agents. The protocol
layer never bypasses enforcement.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "devslm-mcp"
SERVER_VERSION = "0.1.0"

# JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# Callable that actually runs a tool (the security pipeline). Injected so the
# protocol layer stays transport- and enforcement-agnostic.
ToolExecutor = Callable[[str, str, dict], Awaitable[dict]]


class ProtocolError(Exception):
    """A JSON-RPC error to surface to the client."""

    def __init__(self, code: int, message: str, data: object | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


# --- tool catalogue ---------------------------------------------------------------------

# JSON Schema (subset) for each tool the allowlist can grant. External MCP
# clients read these to build their function-calling specs.
TOOL_SCHEMAS: dict[str, dict] = {
    "read_file": {
        "description": "Read a UTF-8 text file from the active repository.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Repository-relative file path."}},
            "required": ["path"],
        },
    },
    "list_tree": {
        "description": "List the repository file tree (optionally at a ref).",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string", "description": "Branch or commit (defaults to HEAD)."}},
        },
    },
    "run_tests": {
        "description": "Run a pytest suite inside the isolated Docker sandbox.",
        "inputSchema": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "Pytest source to execute."}},
            "required": ["code"],
        },
    },
    "read_logs": {
        "description": "Read deployment logs for an environment.",
        "inputSchema": {
            "type": "object",
            "properties": {"env": {"type": "string", "description": "Environment name."}},
        },
    },
    "write_file": {
        "description": "Stage a new file on the review branch.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "patch": {"type": "string"}},
            "required": ["path"],
        },
    },
    "apply_patch": {
        "description": "Apply a reviewed patch to a file on the review branch.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "patch": {"type": "string"}},
            "required": ["path", "patch"],
        },
    },
    "commit_tests": {
        "description": "Commit generated tests to a branch.",
        "inputSchema": {
            "type": "object",
            "properties": {"branch": {"type": "string"}, "path": {"type": "string"}, "content": {"type": "string"}},
        },
    },
    "post_pr_comment": {
        "description": "Post a comment on a pull request.",
        "inputSchema": {
            "type": "object",
            "properties": {"pr": {"type": "integer"}, "body": {"type": "string"}},
            "required": ["pr", "body"],
        },
    },
    "deploy": {
        "description": "Create a deployment (requires human approval).",
        "inputSchema": {
            "type": "object",
            "properties": {"env": {"type": "string"}, "ref": {"type": "string"}},
        },
    },
    "rollback": {
        "description": "Roll back an environment (requires human approval).",
        "inputSchema": {
            "type": "object",
            "properties": {"env": {"type": "string"}, "to": {"type": "string"}},
        },
    },
    "list_issues": {
        "description": "List GitHub issues for a repository (pull requests excluded).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "Repository as owner/name."},
                "state": {"type": "string", "enum": ["open", "closed", "all"], "description": "Issue state filter."},
                "labels": {"type": "string", "description": "Comma-separated label filter."},
                "limit": {"type": "integer", "description": "Max issues to return."},
            },
            "required": ["repo"],
        },
    },
    "search_docs": {
        "description": "Search a repository's source/docs text via GitHub code search.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "Repository as owner/name."},
                "query": {"type": "string", "description": "Text to search for."},
                "limit": {"type": "integer", "description": "Max matches to return."},
            },
            "required": ["repo", "query"],
        },
    },
    "query_db": {
        "description": "Read-only query over an allow-listed DevSLM table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "Allow-listed table name."},
                "limit": {"type": "integer", "description": "Max rows to return."},
            },
            "required": ["table"],
        },
    },
}


def tool_descriptor(name: str) -> dict:
    meta = TOOL_SCHEMAS.get(name, {})
    return {
        "name": name,
        "description": meta.get("description", f"DevSLM tool: {name}."),
        "inputSchema": meta.get("inputSchema", {"type": "object", "properties": {}}),
    }


def list_tools(allowed: list[str]) -> list[dict]:
    """Descriptors for the tools this client is allowed to call (sorted)."""
    return [tool_descriptor(name) for name in sorted(allowed)]


# --- JSON-RPC dispatch ------------------------------------------------------------------


def _ok(msg_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _err(msg_id, code: int, message: str, data: object | None = None) -> dict:
    error: dict = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": msg_id, "error": error}


def error_response(code: int, message: str, msg_id=None) -> dict:
    """Public builder for a JSON-RPC error envelope (used by the transports)."""
    return _err(msg_id, code, message)


def is_notification(message: object) -> bool:
    """True for a JSON-RPC message with no ``id`` (a notification, not a call)."""
    return isinstance(message, dict) and message.get("id") is None


async def handle_message(
    message: dict,
    execute: ToolExecutor,
    agent_id: str,
    allowed_tools: list[str],
) -> dict:
    """Handle one JSON-RPC message and return the JSON-RPC response.

    ``execute(agent_id, tool, args)`` is the enforcement boundary; it is expected
    to raise ``HTTPException`` for pipeline denials, which is surfaced as a
    JSON-RPC tool error (MCP models tool failures as results with ``isError``).
    """
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _err(message.get("id") if isinstance(message, dict) else None, INVALID_REQUEST,
                    "Invalid JSON-RPC 2.0 request")
    msg_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}
    if not isinstance(method, str):
        return _err(msg_id, INVALID_REQUEST, "Missing method")

    if method == "initialize":
        return _ok(msg_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        })

    if method in ("notifications/initialized", "initialized"):
        # Notification: no response body.
        return {"jsonrpc": "2.0", "id": None, "result": None}

    if method == "ping":
        return _ok(msg_id, {})

    if method == "tools/list":
        return _ok(msg_id, {"tools": list_tools(allowed_tools)})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str):
            return _err(msg_id, INVALID_PARAMS, "tools/call requires a tool name")
        if not isinstance(arguments, dict):
            return _err(msg_id, INVALID_PARAMS, "tools/call arguments must be an object")
        try:
            result = await execute(agent_id, name, arguments)
        except Exception as exc:  # pipeline denials + execution failures
            detail = getattr(exc, "detail", None)
            text = json.dumps(detail if detail is not None else str(exc), default=str)
            return _ok(msg_id, {
                "content": [{"type": "text", "text": text}],
                "isError": True,
            })
        return _ok(msg_id, {
            "content": [{"type": "text", "text": json.dumps(result, default=str)}],
            "isError": False,
        })

    return _err(msg_id, METHOD_NOT_FOUND, f"Unknown method: {method}")


async def handle(
    payload: object,
    execute: ToolExecutor,
    agent_id: str,
    allowed_tools: list[str],
) -> object:
    """Handle a single request or a JSON-RPC batch; return response or list."""
    if isinstance(payload, list):
        return [await handle_message(m, execute, agent_id, allowed_tools) for m in payload]
    return await handle_message(payload, execute, agent_id, allowed_tools)


def parse(text: str) -> object:
    """Parse a JSON-RPC payload, raising ``ProtocolError`` on malformed JSON."""
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ProtocolError(PARSE_ERROR, "Parse error") from exc
