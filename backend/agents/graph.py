"""LangGraph orchestration + the agent registry.

The workflow is a real multi-agent graph, not a fixed pipeline:

    START → plan → analyze → code → test → review ─┬─► code   (fix loop)
                                                    └─► deploy → monitor → END

* ``review`` has a **conditional edge**: when the review text flags a real defect
  the run loops back to ``code`` to fix it, bounded by ``workflow_max_fix_iterations``
  (a loop guard), otherwise it proceeds to deploy.
* ``analyze`` runs a **tool loop**: the agent picks a tool from its allowlist and
  the call executes through the six-stage security pipeline (so allowlist,
  approval, sandbox and audit all apply) — agents autonomously invoke tools.
* Every node/tool step is appended to a **trajectory** and charged against a
  per-run **AutonomyBudget** (agents/budget.py); exceeding a limit stops the run
  cleanly with ``stoppedReason`` instead of looping or overspending.

`run_workflow` streams node transitions (and the accumulating trajectory) for the
UI and persists the trajectory via the caller (api/agents.py).
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agents import code_review, debug, devops, docs, test_gen
from agents.budget import AutonomyBudget, BudgetExceeded
from agents.context import compress_context
from agents.llm_client import complete
from agents.routing import NODE_TASKS, model_for_agent, task_for_agent
from config import settings
from llmops.tracing import PRICE_PER_1K_TOKENS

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

# Node → agent id, so the tool loop and trajectory can attribute work per agent.
NODE_AGENT = {
    "plan": "refactor",
    "analyze": "code-review",
    "code": "refactor",
    "test": "test-gen",
    "review": "code-review",
    "deploy": "devops",
    "monitor": "devops",
}

# Static description of the compiled graph, so the UI renders the real topology
# (including the conditional fix loop) instead of a hand-drawn mock.
GRAPH_EDGES = [
    ["plan", "analyze"],
    ["analyze", "code"],
    ["code", "test"],
    ["test", "review"],
    ["review", "deploy"],
    ["deploy", "monitor"],
]
FIX_EDGE = ["review", "code"]  # conditional edge, taken while fixes are needed

_NODE_PROMPTS = {
    "plan": ("You are the planner.", "Outline the steps to resolve this PR."),
    "analyze": (code_review.SYSTEM_PROMPT, "Analyze the change set."),
    "code": (REFACTOR_PROMPT, "Produce the implementation."),
    "test": (test_gen.SYSTEM_PROMPT, "Generate tests for the change."),
    "review": (code_review.SYSTEM_PROMPT, "Review the produced change."),
    "deploy": (devops.SYSTEM_PROMPT, "Prepare the deployment."),
    "monitor": (devops.SYSTEM_PROMPT, "Describe post-deploy monitoring."),
}

# Markers a review uses to flag a defect that warrants one more code pass.
_FIX_MARKERS = re.compile(r"\b(bug|critical|vulnerab|must fix|defect|regression|incorrect)\b", re.I)
_TOOL_CHOICE = re.compile(r"\{.*\}", re.DOTALL)


class WorkflowState(TypedDict, total=False):
    repo: str
    pr: int | str
    context: str
    node: str
    log: list[str]
    trajectory: list[dict]
    outputs: list[dict]
    iterations: int
    needs_fix: bool
    budget: AutonomyBudget
    stopped_reason: str


def _extract_tool_choice(text: str) -> dict | None:
    """Parse a strict-JSON tool choice from model output, or None."""
    match = _TOOL_CHOICE.search(text or "")
    if not match:
        return None
    try:
        choice = json.loads(match.group(0))
    except ValueError:
        return None
    return choice if isinstance(choice, dict) else None


async def _tool_loop(state: WorkflowState, agent_id: str, budget: AutonomyBudget,
                    max_calls: int = 3) -> list[dict]:
    """Bounded ReAct-style loop: the agent chooses a tool, it runs via the pipeline.

    Returns the tool steps taken. Nothing is executed if the model's output is
    not a valid tool choice, so a plain completion (as in tests) is a clean no-op.
    """
    from security import allowlist
    from security.pipeline import secure_tool_call

    tools = allowlist.tools_for(agent_id)
    if not tools:
        return []
    system = (
        "You may call exactly one tool at a time. Reply with strict JSON only: "
        '{"tool": "<name>", "args": {...}} to call a tool, or {"done": true} to finish. '
        f"Available tools: {tools}."
    )
    steps: list[dict] = []
    for _ in range(max_calls):
        prompt = [
            {"role": "system", "content": system},
            {"role": "user", "content":
                f"repo={state.get('repo')} pr={state.get('pr')}\n"
                f"Diff:\n{(state.get('context') or '')[:4000]}"},
        ]
        result = await complete(prompt, task=NODE_TASKS.get("analyze"))
        usage = result.get("usage") or {}
        tokens = int(usage.get("prompt_tokens", 0)) + int(usage.get("completion_tokens", 0))
        budget.charge(steps=1, tokens=tokens, cost_usd=tokens / 1000 * PRICE_PER_1K_TOKENS)
        choice = _extract_tool_choice(result.get("text", ""))
        if not choice or choice.get("done") or not isinstance(choice.get("tool"), str):
            break
        tool = choice["tool"]
        args = choice.get("args") if isinstance(choice.get("args"), dict) else {}
        try:
            outcome = await secure_tool_call(agent_id, tool, args)
        except Exception as exc:  # denial/failure is recorded, never hidden
            detail = getattr(exc, "detail", None)
            outcome = {"error": detail if detail is not None else str(exc)}
        steps.append({
            "node": "tool",
            "tool": tool,
            "args": args,
            "ok": "error" not in outcome,
            "summary": json.dumps(outcome, default=str)[:200],
        })
    return steps


def _make_node(name: str):
    async def _node(state: WorkflowState) -> WorkflowState:
        budget = state["budget"]
        system, user = _NODE_PROMPTS[name]
        prompt = f"{user} (repo={state.get('repo')} pr={state.get('pr')})"
        context = state.get("context") or ""
        saved_tokens = 0
        context_tokens = 0
        if context:
            # Token optimization: compress the diff to the configured budget so a
            # large change set cannot blow the prompt budget. The saving is
            # measured and recorded on the trajectory step (LLMOps).
            compressed = compress_context(context, settings.workflow_context_budget_tokens)
            context = compressed["text"]
            saved_tokens = compressed["tokensSaved"]
            context_tokens = compressed["tokensAfter"]
            prompt += f"\n\nReal pull-request diff:\n{context}"
        result = await complete(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            temperature=0.2,
            task=NODE_TASKS.get(name),
        )
        usage = result.get("usage") or {}
        tokens = int(usage.get("prompt_tokens", 0)) + int(usage.get("completion_tokens", 0))
        cost = tokens / 1000 * PRICE_PER_1K_TOKENS
        budget.charge(steps=1, tokens=tokens, cost_usd=cost)

        text = result.get("text", "")
        step = {
            "node": name,
            "agent": NODE_AGENT.get(name, ""),
            "tokens": tokens,
            "latencyMs": int(usage.get("latency_ms", 0)),
            "contextTokens": context_tokens,
            "savedTokens": saved_tokens,
            "summary": text[:160],
        }
        trajectory = [*state.get("trajectory", []), step]
        # Full (capped) node output, so the UI can show each agent's real answer
        # and derive execution results from it.
        outputs = [
            *state.get("outputs", []),
            {"node": name, "agent": NODE_AGENT.get(name, ""), "text": text[:4000]},
        ]

        # `analyze` also runs the autonomous tool loop.
        if name == "analyze":
            tool_steps = await _tool_loop(state, NODE_AGENT["analyze"], budget)
            trajectory.extend(tool_steps)

        log = list(state.get("log", []))
        log.append(f"{name}: {text[:160]}")
        update: WorkflowState = {
            **state, "node": name, "log": log, "trajectory": trajectory, "outputs": outputs,
        }

        if name == "review":
            needs_fix = bool(_FIX_MARKERS.search(text))
            update["needs_fix"] = needs_fix
            update["iterations"] = int(state.get("iterations", 0)) + (1 if needs_fix else 0)
        return update

    return _node


def _route_after_review(state: WorkflowState) -> str:
    """Conditional edge: loop back to code while fixes are needed and budget allows."""
    if state.get("needs_fix") and int(state.get("iterations", 0)) < settings.workflow_max_fix_iterations:
        return "code"
    return "deploy"


def build_graph():
    graph = StateGraph(WorkflowState)
    for node in NODES:
        graph.add_node(node, _make_node(node))
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "analyze")
    graph.add_edge("analyze", "code")
    graph.add_edge("code", "test")
    graph.add_edge("test", "review")
    graph.add_conditional_edges("review", _route_after_review, {"code": "code", "deploy": "deploy"})
    graph.add_edge("deploy", "monitor")
    graph.add_edge("monitor", END)
    return graph.compile()


_TEST_FN = re.compile(r"(?m)^\s*(?:async\s+)?def\s+test_\w+|^\s*(?:it|test)\s*\(")
_ISSUE_LINE = re.compile(
    r"\b(critical|high|medium|low|bug|vulnerab\w*|defect|regression|incorrect|smell\w*)\b", re.I
)


def summarize_execution(state: WorkflowState) -> dict:
    """Derive the imp.md "Execution Results" from the run's real artifacts.

    Every number comes from the actual graph execution: node steps, the real
    branch change set, the model's own test output, and lines in the agents'
    review text that declare a severity. Nothing is hardcoded.
    """
    trajectory = state.get("trajectory") or []
    node_steps = [s for s in trajectory if s.get("node") != "tool"]
    tool_steps = [s for s in trajectory if s.get("node") == "tool"]
    outputs = {o.get("node"): o.get("text", "") for o in (state.get("outputs") or [])}

    tests = 0
    if outputs.get("test"):
        tests = len(_TEST_FN.findall(outputs["test"]))

    issue_lines: list[str] = []
    for node in ("analyze", "review"):
        for line in (outputs.get(node) or "").splitlines():
            stripped = line.strip(" \t-*#0123456789.")
            if stripped and _ISSUE_LINE.search(stripped) and len(stripped) <= 300:
                issue_lines.append(stripped)

    return {
        "stepsCompleted": len(node_steps),
        "totalNodes": len(NODES),
        "nodes": [s.get("node") for s in node_steps],
        "toolsInvoked": len(tool_steps),
        "testsGenerated": tests,
        "issuesDiscovered": len(issue_lines),
        "issueLines": issue_lines[:20],
        "fixesProposed": int(state.get("iterations", 0)),
    }


async def run_workflow(repo: str, pr: int | str, context: str = "") -> AsyncIterator[dict]:
    """Stream {node, log, trajectory} transitions as the graph executes.

    A run that exceeds its autonomy budget stops cleanly and emits a final
    ``stoppedReason`` rather than looping or overspending.
    """
    compiled = build_graph()
    budget = AutonomyBudget.from_settings()
    state: WorkflowState = {
        "repo": repo, "pr": pr, "context": context, "node": "plan",
        "log": [], "trajectory": [], "outputs": [], "iterations": 0,
        "needs_fix": False, "budget": budget,
    }
    stopped_reason = ""
    try:
        async for event in compiled.astream(state):
            for node_name, delta in event.items():
                state = {**state, **delta}
                yield {"node": node_name, "log": delta.get("log", []),
                       "trajectory": delta.get("trajectory", [])}
    except BudgetExceeded as exc:
        stopped_reason = exc.reason
    yield {
        "node": "done",
        "log": state.get("log", []),
        "trajectory": state.get("trajectory", []),
        "outputs": state.get("outputs", []),
        "iterations": state.get("iterations", 0),
        "budget": budget.snapshot(),
        "stoppedReason": stopped_reason,
        "execution": summarize_execution(state),
    }
