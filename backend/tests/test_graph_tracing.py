"""Tests for LLMOps tracing and the LangGraph orchestration."""

from __future__ import annotations

from sqlmodel import Session

from agents import graph
from db.models import AgentRun, LLMTrace
from db.session import engine
from llmops import tracing


def test_tracing_record_persists_row(client):
    trace = tracing.record(
        "slm-qwen3-base:q4_k_m", "thread-x", "the prompt", "the completion",
        {"prompt_tokens": 100, "completion_tokens": 50, "latency_ms": 900, "ttft_ms": 120},
    )
    assert trace.id is not None
    assert trace.cost_usd >= 0
    with Session(engine) as session:
        row = session.get(LLMTrace, trace.id)
    assert row.tokens_in == 100
    assert row.tokens_out == 50
    assert row.latency_ms == 900


def test_agent_registry_has_six_agents():
    assert len(graph.AGENTS) == 6
    assert set(graph.AGENTS_BY_ID) >= {"code-review", "test-gen", "debug", "docs", "refactor", "devops"}


def test_agent_public_hides_system_prompt():
    public = graph.agent_public(graph.AGENTS[0])
    assert "systemPromptHash" in public
    assert "system_prompt" not in public
    assert len(public["systemPromptHash"]) == 12


def test_build_graph_compiles(client):
    assert graph.build_graph() is not None


async def test_run_workflow_streams_every_node(client, monkeypatch):
    async def fake_complete(messages, **kwargs):
        return {"text": "ok", "usage": {}}

    monkeypatch.setattr("agents.graph.complete", fake_complete)
    events = [event async for event in graph.run_workflow("octo/demo", 1, context="diff")]
    nodes = [e["node"] for e in events]
    assert nodes[0] == "plan"
    assert nodes[-1] == "done"
    assert {"plan", "analyze", "code", "test", "review", "deploy", "monitor"} <= set(nodes)
    # The final event carries the accumulated trajectory and the budget snapshot.
    final = events[-1]
    assert {s["node"] for s in final["trajectory"]} >= {"plan", "review", "deploy"}
    assert final["budget"]["steps"] >= 7
    assert final["stoppedReason"] == ""


def test_budget_charge_enforces_limits():
    from agents.budget import AutonomyBudget, BudgetExceeded

    # Each limit is enforced independently; charge only along one dimension so
    # the assertion pins the exact ceiling that tripped.
    steps = AutonomyBudget(max_steps=2, max_tokens=10_000, max_cost_usd=1.0, max_seconds=60)
    steps.charge(steps=1)
    try:
        steps.charge(steps=2)
        raise AssertionError("expected BudgetExceeded")
    except BudgetExceeded as exc:
        assert "max_steps" in exc.reason

    tokens = AutonomyBudget(max_steps=10, max_tokens=100, max_cost_usd=1.0, max_seconds=60)
    tokens.charge(tokens=10)
    try:
        tokens.charge(tokens=200)
        raise AssertionError("expected BudgetExceeded")
    except BudgetExceeded as exc:
        assert "max_tokens" in exc.reason


def test_route_after_review_loops_while_fix_needed():
    assert graph._route_after_review({"needs_fix": True, "iterations": 1}) == "code"
    assert graph._route_after_review({"needs_fix": True, "iterations": 2}) == "deploy"
    assert graph._route_after_review({"needs_fix": False, "iterations": 1}) == "deploy"


async def test_run_workflow_loops_back_on_defect(client, monkeypatch):
    async def fake_complete(messages, **kwargs):
        return {"text": "critical bug found", "usage": {}}

    monkeypatch.setattr("agents.graph.complete", fake_complete)
    events = [event async for event in graph.run_workflow("octo/demo", 1, context="diff")]
    nodes = [e["node"] for e in events]
    assert nodes.count("code") >= 2  # review → code fix loop ran
    assert events[-1]["iterations"] == 2  # bounded by workflow_max_fix_iterations


async def test_run_workflow_stops_on_budget(client, monkeypatch):
    from config import settings

    async def fake_complete(messages, **kwargs):
        return {"text": "ok", "usage": {}}

    monkeypatch.setattr("agents.graph.complete", fake_complete)
    monkeypatch.setattr(settings, "autonomy_max_steps", 2)
    final = [event async for event in graph.run_workflow("octo/demo", 1, context="diff")][-1]
    assert final["stoppedReason"].startswith("max_steps")
    assert "deploy" not in [s["node"] for s in final["trajectory"]]


async def test_run_workflow_tool_loop_invokes_tool(client, monkeypatch):
    calls: list[tuple] = []

    async def fake_tool(agent_id, tool, args):
        calls.append((agent_id, tool, args))
        return {"tool": tool, "ok": True}

    choices = iter(['{"tool": "read_file", "args": {"path": "src/app.py"}}', '{"done": true}'])

    async def fake_complete(messages, **kwargs):
        if "call exactly one tool" in messages[0]["content"]:
            return {"text": next(choices), "usage": {}}
        return {"text": "ok", "usage": {}}

    monkeypatch.setattr("security.pipeline.secure_tool_call", fake_tool)
    monkeypatch.setattr("agents.graph.complete", fake_complete)
    events = [event async for event in graph.run_workflow("octo/demo", 1, context="diff")]
    assert calls == [("code-review", "read_file", {"path": "src/app.py"})]
    tool_steps = [s for s in events[-1]["trajectory"] if s["node"] == "tool"]
    assert tool_steps and tool_steps[0]["tool"] == "read_file"


def test_workflow_run_persists_trajectory(client, repo, monkeypatch):
    async def fake_complete(messages, **kwargs):
        return {"text": "ok", "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    monkeypatch.setattr("agents.graph.complete", fake_complete)
    client.post("/api/agents/workflow/run", json={"repo": repo["fullName"], "pr": 1})

    data = client.get("/api/ops/trajectories").json()
    row = next(t for t in data["trajectories"] if t["repo"] == repo["fullName"])
    assert row["status"] == "done"
    assert row["tokens"] > 0
    assert any(s["node"] == "review" for s in row["steps"])
    assert client.get(f"/api/ops/trajectories/{row['id']}").json()["id"] == row["id"]


def test_trajectory_not_found(client):
    assert client.get("/api/ops/trajectories/999999").status_code == 404


def test_agent_status_reflects_real_runs(client):
    with Session(engine) as session:
        session.add(AgentRun(agent_id="debug", thread_id="unit-status", status="done", node="done"))
        session.commit()
    statuses = {r["id"]: r for r in client.get("/api/agents/status").json()}
    assert statuses["debug"]["lastStatus"] == "done"


def test_metrics_reflect_database(client, repo):
    summary = client.get("/api/metrics/summary").json()
    assert summary["repositories"] >= 1
    assert summary["prsTracked"] >= 0
    assert summary["testsGenerated"] >= 0


def test_ops_summary_aggregates_traces(client):
    data = client.get("/api/ops/summary").json()
    assert {
        "requestsPerDay", "tokens", "inputTokens", "outputTokens", "costUsd",
        "p50LatencyMs", "p95LatencyMs", "ttftP50Ms", "ttftP95Ms", "models",
    } == set(data)
    assert data["requestsPerDay"] >= 1
    # Per-model breakdown powers model-version monitoring.
    assert isinstance(data["models"], list)


def test_ops_optimization_reports_measured_savings(client):
    data = client.get("/api/ops/optimization").json()
    assert set(data) == {"trajectories", "compressedSteps", "contextTokens", "tokensSaved", "reductionPct"}
    # Nothing is fabricated: an empty store reports zero, not an invented saving.
    assert data["tokensSaved"] >= 0
    assert 0.0 <= data["reductionPct"] <= 1.0


def test_compress_context_preserves_diff_and_saves_tokens():
    from agents.context import compress_context

    header = (
        "diff --git a/src/app.py b/src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n"
        "@@ -1,200 +1,201 @@\n"
    )
    unchanged = "".join(f" context line number {i}\n" for i in range(200))
    diff = header + unchanged + "+    # a changed line\n"
    result = compress_context(diff, budget_tokens=200)
    assert result["compressed"] is True
    assert result["tokensSaved"] > 0
    assert result["tokensAfter"] < result["tokensBefore"]
    # File header and the changed line survive; the unchanged run is collapsed.
    assert "diff --git" in result["text"]
    assert "# a changed line" in result["text"]


def test_compress_context_passthrough_within_budget():
    from agents.context import compress_context

    result = compress_context("short diff\n", budget_tokens=1000)
    assert result["compressed"] is False
    assert result["tokensSaved"] == 0
    assert result["text"] == "short diff\n"


def test_health_endpoint(client):
    assert client.get("/api/health").json() == {"status": "ok"}
