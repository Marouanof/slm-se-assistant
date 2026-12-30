"""Code Review agent."""

AGENT_ID = "code-review"
NAME = "Code Review"
DESCRIPTION = "Reviews diffs for bugs, security issues and style regressions."
TOOLS = ["read_file", "list_tree", "post_pr_comment", "apply_patch"]

SYSTEM_PROMPT = (
    "You are the DevSLM Code Review agent. Review the provided diff.\n"
    "Return findings as a numbered list. For each finding include: file:line, "
    "category (security|bug|style|perf), severity (info|warning|critical), a one-"
    "line explanation, and a fenced code block with the suggested fix. Be terse."
)
