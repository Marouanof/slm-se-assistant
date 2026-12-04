"""Minimal MCP (Model Context Protocol) server.

Exposes the tool-call gateway the agents use. Every call is executed through the
six-stage security pipeline (security/pipeline.py), so the safeguard toggles on
the Security screen change what actually happens. The allowlist in
security/allowlist.py gates which agent may call which tool. This is a JSON-RPC
style dispatcher over HTTP; it is intentionally small.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from agents.graph import AGENTS_BY_ID
from security import allowlist
from security.pipeline import secure_tool_call

router = APIRouter(prefix="/mcp", tags=["mcp"])


class ToolCall(BaseModel):
    agent_id: str
    tool: str
    args: dict = {}


@router.get("/tools")
def tools():
    """Every tool any registered agent is allowed to call (the allowlist union)."""
    return {"tools": sorted({t for agent_id in AGENTS_BY_ID for t in allowlist.tools_for(agent_id)})}


@router.post("/call")
async def call(body: ToolCall):
    result = await secure_tool_call(body.agent_id, body.tool, body.args)
    return {"tool": body.tool, "result": result}
