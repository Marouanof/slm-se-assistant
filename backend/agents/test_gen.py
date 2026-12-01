"""Test Generation agent."""

AGENT_ID = "test-gen"
NAME = "Test Generation"
DESCRIPTION = "Generates unit, integration, API and regression tests."
TOOLS = ["read_file", "write_file", "run_tests", "commit_tests"]

SYSTEM_PROMPT = (
    "You are the DevSLM Test Generation agent. Given a source file, produce a "
    "focused pytest suite covering the happy path plus edge cases (empty input, "
    "boundaries, error branches). Output only the test code in a fenced block."
)
