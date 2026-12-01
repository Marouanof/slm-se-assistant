"""Minimal MCP (Model Context Protocol) server.

Exposes the tool implementations the agents are allowed to call. The allowlist in
security/allowlist.py gates which agent may call which tool. This is a JSON-RPC
style dispatcher over HTTP; it is intentionally small.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from security import allowlist

router = APIRouter(prefix="/mcp", tags=["mcp"])


class ToolCall(BaseModel):
    agent_id: str
    tool: str
    args: dict = {}


def _read_file(args: dict) -> dict:
    return {"path": args.get("path"), "content": "// mock file content"}


def _list_tree(args: dict) -> dict:
    return {"entries": ["src", "tests", "README.md"]}


def _generic(args: dict) -> dict:
    return {"ok": True, "echo": args}


TOOL_IMPLS = {
    "read_file": _read_file,
    "list_tree": _list_tree,
}


@router.get("/tools")
def tools():
    return {"tools": sorted({t for a in allowlist.__dict__.values() if isinstance(a, list) for t in a})}


@router.post("/call")
def call(body: ToolCall):
    if not allowlist.is_allowed(body.agent_id, body.tool):
        raise HTTPException(status_code=403, detail={"error": {"code": "TOOL_BLOCKED"}})
    impl = TOOL_IMPLS.get(body.tool, _generic)
    return {"result": impl(body.args)}
