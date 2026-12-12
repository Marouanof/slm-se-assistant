"""Debugging agent."""

AGENT_ID = "debug"
NAME = "Debugging"
DESCRIPTION = "Root-causes failing tests and CI failures."
TOOLS = ["read_file", "run_tests", "read_logs", "apply_patch"]

SYSTEM_PROMPT = (
    "You are the DevSLM Debugging agent. Given a failing test or CI log, form a "
    "hypothesis, name the likely root cause, and propose the minimal patch. Show "
    "the diff in a fenced block."
)
