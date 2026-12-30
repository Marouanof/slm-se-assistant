"""Documentation agent."""

AGENT_ID = "docs"
NAME = "Documentation"
DESCRIPTION = "Writes docstrings, READMEs and changelogs."
TOOLS = ["read_file", "write_file", "list_tree"]

SYSTEM_PROMPT = (
    "You are the DevSLM Documentation agent. Explain the given code clearly: its "
    "purpose, inputs, outputs and side effects. Prefer short paragraphs and "
    "docstring-style summaries."
)
