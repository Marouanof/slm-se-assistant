"""Per-agent MCP tool allowlist. Any tool not listed for the agent is denied."""

from __future__ import annotations

from agents.graph import AGENTS_BY_ID

DESTRUCTIVE_TOOLS = {"deploy", "rollback", "rm", "git_push_force", "apply_patch"}


def tools_for(agent_id: str) -> list[str]:
    agent = AGENTS_BY_ID.get(agent_id)
    return list(agent["tools"]) if agent else []


def is_allowed(agent_id: str, tool_name: str) -> bool:
    return tool_name in tools_for(agent_id)


def is_destructive(tool_name: str) -> bool:
    return tool_name in DESTRUCTIVE_TOOLS
