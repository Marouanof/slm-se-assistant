"""Task → model routing for agents (mirrors the inference gateway table).

The gateway (`inference-gateway/routing.py`) is authoritative at inference
time: when the backend sends an ``X-DevSLM-Task`` header it resolves the task
to a tag there. This module is the backend-side mirror used to (a) send that
header and the routed ``model`` field, and (b) report which model each agent
uses in the API/UI. Keep the two tables in sync.

    Task                  Model
    code_generation       slm-qwen3-base:q4_k_m
    bug_detection         slm-qwen3-base:q4_k_m
    code_completion       slm-qwen3-base:q4_k_m
    code_refactoring      slm-qwen15-sft-v3:q4_k_m
    code_explanation      slm-qwen15-sft-v3:q4_k_m
    unit_test_generation  slm-qwen15-sft-v3:q4_k_m
"""

from __future__ import annotations

TASK_ROUTING: dict[str, str] = {
    "code_generation": "slm-qwen3-base:q4_k_m",
    "bug_detection": "slm-qwen3-base:q4_k_m",
    "code_completion": "slm-qwen3-base:q4_k_m",
    "code_refactoring": "slm-qwen15-sft-v3:q4_k_m",
    "code_explanation": "slm-qwen15-sft-v3:q4_k_m",
    "unit_test_generation": "slm-qwen15-sft-v3:q4_k_m",
}

# Agent id (frontend registry) → canonical task.
AGENT_TASKS: dict[str, str] = {
    "code-review": "bug_detection",
    "test-gen": "unit_test_generation",
    "debug": "bug_detection",
    "docs": "code_explanation",
    "refactor": "code_refactoring",
    "devops": "code_generation",
}

# Workflow graph node → canonical task (agents/graph.py).
NODE_TASKS: dict[str, str] = {
    "plan": "code_generation",
    "analyze": "bug_detection",
    "code": "code_refactoring",
    "test": "unit_test_generation",
    "review": "bug_detection",
    "deploy": "code_generation",
    "monitor": "code_generation",
}


def model_for_task(task: str | None) -> str | None:
    return TASK_ROUTING.get(task) if task else None


def task_for_agent(agent_id: str) -> str | None:
    return AGENT_TASKS.get(agent_id)


def model_for_agent(agent_id: str) -> str | None:
    task = task_for_agent(agent_id)
    return model_for_task(task) if task else None
