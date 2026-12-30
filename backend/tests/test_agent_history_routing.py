"""Agent task→model routing and persisted chat history."""

from __future__ import annotations

EXPECTED = {
    "code-review": ("bug_detection", "slm-qwen3-base:q4_k_m"),
    "test-gen": ("unit_test_generation", "slm-qwen15-sft-v3:q4_k_m"),
    "debug": ("bug_detection", "slm-qwen3-base:q4_k_m"),
    "docs": ("code_explanation", "slm-qwen15-sft-v3:q4_k_m"),
    "refactor": ("code_refactoring", "slm-qwen15-sft-v3:q4_k_m"),
    "devops": ("code_generation", "slm-qwen3-base:q4_k_m"),
}


def test_routing_table_matches_gateway():
    from agents.routing import TASK_ROUTING, model_for_agent, task_for_agent

    assert TASK_ROUTING == {
        "code_generation": "slm-qwen3-base:q4_k_m",
        "bug_detection": "slm-qwen3-base:q4_k_m",
        "code_completion": "slm-qwen3-base:q4_k_m",
        "code_refactoring": "slm-qwen15-sft-v3:q4_k_m",
        "code_explanation": "slm-qwen15-sft-v3:q4_k_m",
        "unit_test_generation": "slm-qwen15-sft-v3:q4_k_m",
    }
    for agent_id, (task, model) in EXPECTED.items():
        assert task_for_agent(agent_id) == task
        assert model_for_agent(agent_id) == model


def test_agent_list_reports_task_and_model(client):
    agents = {a["id"]: a for a in client.get("/api/agents").json()}
    for agent_id, (task, model) in EXPECTED.items():
        assert agents[agent_id]["task"] == task
        assert agents[agent_id]["model"] == model


def test_chat_routes_task_and_persists_history(client, monkeypatch):
    captured = {}

    async def fake_stream(messages, model="m", fail=None, task=None, **kwargs):
        captured["model"] = model
        captured["task"] = task
        yield ("token", "generated answer")
        yield ("usage", {"prompt_tokens": 2, "completion_tokens": 2})

    monkeypatch.setattr("api.agents.stream_chat", fake_stream)
    thread = "history-test-thread"
    resp = client.post(
        "/api/agents/test-gen/chat",
        json={"threadId": thread, "messages": [{"role": "user", "content": "write a test"}]},
    )
    assert resp.status_code == 200
    assert captured["task"] == "unit_test_generation"
    assert captured["model"] == "slm-qwen15-sft-v3:q4_k_m"
    assert '"model": "slm-qwen15-sft-v3:q4_k_m"' in resp.text

    history = client.get(f"/api/agents/test-gen/history?threadId={thread}").json()
    roles = [(m["role"], m["content"]) for m in history["messages"]]
    assert roles == [("user", "write a test"), ("assistant", "generated answer")]
    assert history["messages"][1]["model"] == "slm-qwen15-sft-v3:q4_k_m"

    cleared = client.delete(f"/api/agents/test-gen/history?threadId={thread}").json()
    assert cleared["cleared"] == 2
    assert client.get(f"/api/agents/test-gen/history?threadId={thread}").json()["messages"] == []


def test_chat_survives_repo_context_failure(client, monkeypatch):
    """A transient GitHub/DNS failure while fetching repo context must not
    abort the chat: warn, answer ungrounded, and persist BOTH messages
    (previously the user message was stored with no assistant reply)."""
    import httpx

    async def failing_context(repo, prompt):
        raise httpx.ConnectError("No address associated with hostname", request=httpx.Request("GET", "https://api.github.com"))

    async def fake_stream(messages, model="m", fail=None, task=None, **kwargs):
        yield ("token", "ungrounded answer")
        yield ("usage", {"prompt_tokens": 1, "completion_tokens": 1})

    monkeypatch.setattr("api.agents._repo_context", failing_context)
    monkeypatch.setattr("api.agents.stream_chat", fake_stream)
    thread = "context-failure-thread"
    resp = client.post(
        "/api/agents/test-gen/chat",
        json={
            "threadId": thread,
            "repo": "octo/demo",
            "messages": [{"role": "user", "content": "explain add in src/app.py"}],
        },
    )
    assert resp.status_code == 200
    assert "repo_context_unavailable" in resp.text
    assert "ungrounded answer" in resp.text

    history = client.get(f"/api/agents/test-gen/history?threadId={thread}").json()
    roles = [(m["role"], m["content"]) for m in history["messages"]]
    assert roles == [("user", "explain add in src/app.py"), ("assistant", "ungrounded answer")]
