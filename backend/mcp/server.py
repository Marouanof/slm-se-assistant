"""MCP (Model Context Protocol) server for DevSLM.

Exposes the agent tool-call gateway over the real MCP protocol. The protocol
logic lives in ``mcp/protocol.py`` (JSON-RPC 2.0, MCP ``2024-11-05``); this
module wires it to two things:

* **Streamable HTTP transport** — ``POST /mcp`` accepts one JSON-RPC request or a
  JSON-RPC batch and answers with JSON. This is the spec transport an MCP client
  uses over the network.
* **Legacy convenience routes** — ``GET /mcp/tools`` and ``POST /mcp/call`` keep
  the small in-app/UI surface that predates the protocol endpoint.

Every ``tools/call`` is executed through the six-stage security pipeline
(``security/pipeline.py``), so the safeguard toggles on the Security screen change
what actually happens, and the allowlist in ``security/allowlist.py`` gates which
identity may call which tool. External MCP clients are attributed to a scoped
``mcp-client`` identity.
"""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from agents.graph import AGENTS_BY_ID
from mcp import protocol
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
    union = {t for agent_id in AGENTS_BY_ID for t in allowlist.tools_for(agent_id)}
    union.update(allowlist.MCP_CLIENT_TOOLS)
    return {"tools": sorted(union)}


@router.post("/call")
async def call(body: ToolCall):
    result = await secure_tool_call(body.agent_id, body.tool, body.args)
    return {"tool": body.tool, "result": result}


@router.get("/info")
def info():
    """Advertise the MCP endpoint: protocol revision, transports, capabilities."""
    return {
        "server": {"name": protocol.SERVER_NAME, "version": protocol.SERVER_VERSION},
        "protocolVersion": protocol.PROTOCOL_VERSION,
        "transports": ["streamable-http", "stdio"],
        "endpoint": "/mcp",
        "capabilities": {"tools": {"listChanged": False}},
        "defaultAgent": allowlist.MCP_CLIENT_ID,
    }


def _agent_id(header_agent: str | None) -> str:
    """Resolve the calling identity; external clients default to ``mcp-client``.

    A client may attribute its calls to a registered agent (e.g. ``devops``) via
    the ``X-DevSLM-Agent`` header, in which case that agent's narrower allowlist
    applies. Unknown values fall back to the scoped MCP client identity.
    """
    if header_agent and (header_agent in AGENTS_BY_ID or header_agent == allowlist.MCP_CLIENT_ID):
        return header_agent
    return allowlist.MCP_CLIENT_ID


async def _execute(agent_id: str, tool: str, args: dict) -> dict:
    return await secure_tool_call(agent_id, tool, args)


@router.post("")
async def rpc(request: Request, x_devslm_agent: str | None = Header(default=None)):
    """Streamable HTTP transport: JSON-RPC 2.0 request (or batch) → JSON response."""
    raw = await request.body()
    try:
        payload = protocol.parse(raw.decode("utf-8"))
    except protocol.ProtocolError as exc:
        return JSONResponse(status_code=400, content=protocol.error_response(exc.code, exc.message))

    agent_id = _agent_id(x_devslm_agent)
    allowed = allowlist.tools_for(agent_id)
    if isinstance(payload, list):
        # A batch parses per-message so one bad entry cannot mask the rest.
        response: list[dict] = []
        for message in payload:
            try:
                resolved = await protocol.handle(message, _execute, agent_id, allowed)
            except protocol.ProtocolError as exc:
                resolved = protocol.error_response(exc.code, exc.message)
            if protocol.is_notification(resolved) and "error" not in resolved:
                continue  # drop notifications from the batch response
            response.append(resolved)
        return JSONResponse(content=response)

    result = await protocol.handle(payload, _execute, agent_id, allowed)
    if protocol.is_notification(result) and "error" not in result:
        # A lone notification gets an empty 202, per the transport spec.
        return JSONResponse(status_code=202, content={"jsonrpc": "2.0", "id": None, "result": None})
    return JSONResponse(content=result)


@router.get("")
async def rpc_ready():
    """A GET on the MCP endpoint confirms the server is up (no SSE stream)."""
    raise HTTPException(
        status_code=405,
        detail={"error": {"code": "METHOD_NOT_ALLOWED", "message": "Use POST for JSON-RPC; see GET /mcp/info."}},
    )
