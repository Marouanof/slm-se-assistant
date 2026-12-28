"""stdio transport for the DevSLM MCP server.

Run with:

    DEVSLM_API_URL=http://localhost:8000 DEVSLM_API_TOKEN=<jwt> \\
        python -m mcp.stdio

It reads newline-delimited JSON-RPC 2.0 messages from stdin and writes the
responses to stdout — the transport MCP clients (Claude Desktop, IDE agents)
launch a local subprocess with. The messages are forwarded verbatim to the
running backend's Streamable HTTP endpoint (``POST /mcp``), so there is exactly
one enforcement path: the six-stage security pipeline. Nothing is executed in
this process.

Configuration (environment):
  ``DEVSLM_API_URL``   backend base URL (default ``http://localhost:8000``)
  ``DEVSLM_API_TOKEN`` bearer JWT obtained from ``POST /api/auth/unlock``
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

import httpx


def _log(message: str) -> None:
    """Diagnostics go to stderr so they never corrupt the JSON-RPC stdout stream."""
    print(f"[devslm-mcp] {message}", file=sys.stderr, flush=True)


async def _run() -> int:
    base = os.environ.get("DEVSLM_API_URL", "http://localhost:8000").rstrip("/")
    token = os.environ.get("DEVSLM_API_TOKEN", "")
    endpoint = f"{base}/mcp"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    agent = os.environ.get("DEVSLM_AGENT_ID")
    if agent:
        headers["X-DevSLM-Agent"] = agent

    _log(f"stdio bridge ready -> {endpoint}")

    async with httpx.AsyncClient(timeout=300) as client:
        while True:
            line = await asyncio.to_thread(sys.stdin.readline)
            if not line:
                return 0  # stdin closed: client exited
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                sys.stdout.write(json.dumps(
                    {"jsonrpc": "2.0", "id": None,
                     "error": {"code": -32700, "message": "Parse error"}}) + "\n")
                sys.stdout.flush()
                continue
            try:
                resp = await client.post(endpoint, headers=headers, content=line)
            except httpx.HTTPError as exc:
                _log(f"backend unreachable: {exc}")
                sys.stdout.write(json.dumps(
                    {"jsonrpc": "2.0", "id": message.get("id"),
                     "error": {"code": -32603, "message": f"Backend unreachable: {exc}"}}) + "\n")
                sys.stdout.flush()
                continue
            # Notifications produce a 202 with a null id and are not answered.
            if resp.status_code == 202:
                continue
            sys.stdout.write(resp.text.rstrip("\n") + "\n")
            sys.stdout.flush()


def main() -> None:
    try:
        raise SystemExit(asyncio.run(_run()))
    except KeyboardInterrupt:
        raise SystemExit(0)


if __name__ == "__main__":
    main()
