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
    nodes = [event["node"] async for event in graph.run_workflow("octo/demo", 1, context="diff")]
    assert nodes[0] == "plan"
    assert nodes[-1] == "done"
    assert {"plan", "analyze", "code", "test", "review", "deploy", "monitor"} <= set(nodes)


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
    assert set(data) == {"requestsPerDay", "tokens", "costUsd", "p50LatencyMs", "p95LatencyMs"}
    assert data["requestsPerDay"] >= 1


def test_health_endpoint(client):
    assert client.get("/api/health").json() == {"status": "ok"}
