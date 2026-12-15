"""LangGraph orchestration + the agent registry.

The graph walks plan -> analyze -> code -> test -> review -> deploy -> monitor -> done.
Each node is an async function that calls the live inference gateway with that
agent's system prompt. `run_workflow` streams node transitions for the UI.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agents import code_review, debug, devops, docs, test_gen
from agents.llm_client import complete
from agents.routing import NODE_TASKS, model_for_agent, task_for_agent

# --------------------------------------------------------------------------------------
# Agent registry (6 specialist agents surfaced in the UI)
# --------------------------------------------------------------------------------------

REFACTOR_PROMPT = (
    "You are the DevSLM Refactor agent. Propose a behaviour-preserving refactor of "
    "the given code. Explain the motivation, then show the diff in a fenced block."
)

AGENTS: list[dict] = [
    {"id": code_review.AGENT_ID, "name": code_review.NAME, "description": code_review.DESCRIPTION,
     "tools": code_review.TOOLS, "system_prompt": code_review.SYSTEM_PROMPT},
    {"id": test_gen.AGENT_ID, "name": test_gen.NAME, "description": test_gen.DESCRIPTION,
     "tools": test_gen.TOOLS, "system_prompt": test_gen.SYSTEM_PROMPT},
    {"id": debug.AGENT_ID, "name": debug.NAME, "description": debug.DESCRIPTION,
     "tools": debug.TOOLS, "system_prompt": debug.SYSTEM_PROMPT},
    {"id": docs.AGENT_ID, "name": docs.NAME, "description": docs.DESCRIPTION,
     "tools": docs.TOOLS, "system_prompt": docs.SYSTEM_PROMPT},
    {"id": "refactor", "name": "Refactor", "description": "Behaviour-preserving code cleanups.",
     "tools": ["read_file", "write_file", "apply_patch"], "system_prompt": REFACTOR_PROMPT},
    {"id": devops.AGENT_ID, "name": devops.NAME, "description": devops.DESCRIPTION,
     "tools": devops.TOOLS, "system_prompt": devops.SYSTEM_PROMPT},
]

AGENTS_BY_ID = {a["id"]: a for a in AGENTS}


def agent_public(agent: dict) -> dict:
    """Shape for the list endpoint: no raw system prompt, just a hash.

    ``task``/``model`` report the routed model for this agent
    (agents/routing.py, applied at the gateway via X-DevSLM-Task).
    """
    return {
        "id": agent["id"],
        "name": agent["name"],
        "description": agent["description"],
        "status": "idle",
        "tools": agent["tools"],
        "systemPromptHash": _hash(agent["system_prompt"]),
        "task": task_for_agent(agent["id"]),
        "model": model_for_agent(agent["id"]),
    }


def _hash(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode()).hexdigest()[:12]


# --------------------------------------------------------------------------------------
# Workflow graph
# --------------------------------------------------------------------------------------

NODES = ["plan", "analyze", "code", "test", "review", "deploy", "monitor"]

_NODE_PROMPTS = {
    "plan": ("You are the planner.", "Outline the steps to resolve this PR."),
    "analyze": (code_review.SYSTEM_PROMPT, "Analyze the change set."),
    "code": (REFACTOR_PROMPT, "Produce the implementation."),
    "test": (test_gen.SYSTEM_PROMPT, "Generate tests for the change."),
    "review": (code_review.SYSTEM_PROMPT, "Review the produced change."),
    "deploy": (devops.SYSTEM_PROMPT, "Prepare the deployment."),
    "monitor": (devops.SYSTEM_PROMPT, "Describe post-deploy monitoring."),
}


class WorkflowState(TypedDict, total=False):
    repo: str
    pr: int
    context: str
    node: str
    log: list[str]


def _make_node(name: str):
    async def _node(state: WorkflowState) -> WorkflowState:
        system, user = _NODE_PROMPTS[name]
        prompt = f"{user} (repo={state.get('repo')} pr={state.get('pr')})"
        context = state.get("context") or ""
        if context:
            prompt += f"\n\nReal pull-request diff:\n{context}"
        result = await complete(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            temperature=0.2,
            task=NODE_TASKS.get(name),
        )
        log = list(state.get("log", []))
        log.append(f"{name}: {result['text'][:160]}")
        return {**state, "node": name, "log": log}

    return _node


def build_graph():
    graph = StateGraph(WorkflowState)
    for node in NODES:
        graph.add_node(node, _make_node(node))
    graph.add_edge(START, NODES[0])
    for a, b in zip(NODES, NODES[1:]):
        graph.add_edge(a, b)
    graph.add_edge(NODES[-1], END)
    return graph.compile()


async def run_workflow(repo: str, pr: int, context: str = "") -> AsyncIterator[dict]:
    """Stream {node, log} transitions as the graph executes."""
    compiled = build_graph()
    state: WorkflowState = {"repo": repo, "pr": pr, "context": context, "node": "plan", "log": []}
    async for event in compiled.astream(state):
        # event is {node_name: state_delta}
        for node_name, delta in event.items():
            yield {"node": node_name, "log": delta.get("log", [])}
    yield {"node": "done", "log": state.get("log", [])}
