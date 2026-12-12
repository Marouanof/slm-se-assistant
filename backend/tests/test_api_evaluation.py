"""Evaluation routes: real harness, empty state, export and parsing helpers."""

from __future__ import annotations

from sqlmodel import Session

from db.session import engine


def test_eval_runs_start_empty(client):
    assert client.get("/api/evaluation/runs").json()["runs"] == []


def test_eval_run_missing_404(client):
    assert client.get("/api/evaluation/runs/does-not-exist").status_code == 404


def test_export_handles_empty_state(client):
    resp = client.post("/api/evaluation/export")
    assert resp.status_code == 200
    assert "# DevSLM Evaluation Report" in resp.text
    assert "No evaluation runs" in resp.text


def test_extract_code_and_next_id():
    from api.evaluation import _extract_code, _next_id

    assert _extract_code("```python\nx = 1\n```") == "x = 1"
    assert _extract_code("no fence here") is None
    with Session(engine) as session:
        assert _next_id(session).startswith("run-")


def test_sparkline():
    from api.evaluation import _sparkline

    assert _sparkline([]) == ""
    assert _sparkline([1, 2, 3]).startswith("data:image/svg+xml;base64,")


def test_summarise_metrics():
    from api.evaluation import _summarise

    results = [{
        "compiled": True, "passed": 3, "failed": 0, "coverage": 0.9, "sandboxed": True,
        "runtimeMs": 100, "llmMs": 500, "tokensIn": 100, "tokensOut": 200, "ttftMs": 50,
    }]
    metrics = _summarise(results)
    assert metrics["passAt10"] == 1.0
    assert metrics["coverage"] == 0.9
    # Labelled-dataset metrics are no longer carried forward.
    assert "bugF1" not in metrics


def test_evaluation_harness_writes_real_run(client, monkeypatch, repo):
    async def fake_complete(messages, **kwargs):
        return {"text": "```python\ndef test_a():\n    assert True\n```",
                "usage": {"prompt_tokens": 10, "completion_tokens": 20, "ttft_ms": 5}}

    async def fake_run_file(code, filename="x", queue=None, files=None, target=""):
        return {"passed": 1, "failed": 0, "coverage": 0.9, "sandboxed": True,
                "runtimeMs": 10, "output": "ok", "assertions": 1}

    monkeypatch.setattr("api.evaluation.complete", fake_complete)
    monkeypatch.setattr("api.evaluation.sandbox.run_test_file", fake_run_file)

    data = client.post("/api/evaluation/run", json={
        "repo": repo["fullName"], "model": "slm-qwen3-base:q4_k_m", "limit": 2,
    }).json()
    assert data["run"]["id"] == "run-0001"
    assert data["instances"] == 2
    assert data["run"]["repo"] == repo["fullName"]
    assert data["run"]["metrics"]["sandboxed"] is True
    assert set(data["run"]["ablations"]) == set()

    listed = client.get("/api/evaluation/runs").json()["runs"]
    assert listed[0]["id"] == "run-0001"
    assert client.get("/api/evaluation/runs/run-0001").status_code == 200
