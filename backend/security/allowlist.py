"""Per-agent MCP tool allowlist. Any tool not listed for the agent is denied."""

from __future__ import annotations

from agents.graph import AGENTS_BY_ID

DESTRUCTIVE_TOOLS = {"deploy", "rollback", "rm", "git_push_force", "apply_patch"}

# External MCP clients (Claude Desktop, IDE agents, …) connect through the MCP
# server without belonging to the in-app agent registry. They get a scoped,
# read-mostly identity: the destructive deploy/rollback tools are deliberately
# excluded so a third-party client can never trigger a production action.
MCP_CLIENT_ID = "mcp-client"
MCP_CLIENT_TOOLS = [
    "read_file",
    "list_tree",
    "run_tests",
    "read_logs",
    "write_file",
    "apply_patch",
    "commit_tests",
    "post_pr_comment",
    # Read-only breadth: issue tracker, repo doc search, allow-listed DB reads.
    "list_issues",
    "search_docs",
    "query_db",
]


def tools_for(agent_id: str) -> list[str]:
    if agent_id == MCP_CLIENT_ID:
        return list(MCP_CLIENT_TOOLS)
    agent = AGENTS_BY_ID.get(agent_id)
    return list(agent["tools"]) if agent else []


def is_allowed(agent_id: str, tool_name: str) -> bool:
    return tool_name in tools_for(agent_id)


def is_destructive(tool_name: str) -> bool:
    return tool_name in DESTRUCTIVE_TOOLS
