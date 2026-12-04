"""Evaluation routes: fixtures, export and the real POST /run harness."""

from __future__ import annotations

import json


def test_eval_runs_list(client):
    assert client.get("/api/evaluation/runs").json()["runs"]


def test_eval_run_detail_and_404(client):
    run_id = client.get("/api/evaluation/runs").json()["runs"][0]["id"]
    assert client.get(f"/api/evaluation/runs/{run_id}").status_code == 200
    assert client.get("/api/evaluation/runs/does-not-exist").status_code == 404


def test_export_markdown(client):
    resp = client.post("/api/evaluation/export")
    assert resp.status_code == 200
    assert "# DevSLM Evaluation Report" in resp.text


def test_extract_code_and_next_id():
    from api.evaluation import _extract_code, _next_id

    assert _extract_code("```python\nx = 1\n```") == "x = 1"
    assert _extract_code("no fence here") is None
    assert _next_id([{"id": "run-0007"}, {"id": "run-0042"}]) == "run-0043"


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
    metrics = _summarise(results, {"bugF1": 0.5})
    assert metrics["passAt10"] == 1.0
    assert metrics["coverage"] == 0.9
    assert metrics["bugF1"] == 0.5


def test_evaluation_harness_writes_fresh_run(client, monkeypatch, tmp_path):
    (tmp_path / "evaluation-runs.json").write_text(json.dumps({
        "runs": [{
            "id": "run-0001", "model": "qwen-7b-lora", "dataset": "swesmith-v1",
            "metrics": {"passAt10": 0.1}, "ablations": {},
        }]
    }))

    async def fake_complete(messages, **kwargs):
        return {"text": "```python\ndef test_a():\n    assert True\n```",
                "usage": {"prompt_tokens": 10, "completion_tokens": 20, "ttft_ms": 5}}

    async def fake_run_file(code, filename="x", queue=None):
        return {"passed": 1, "failed": 0, "coverage": 0.9, "sandboxed": True,
                "runtimeMs": 10, "output": "ok"}

    monkeypatch.setattr("api.evaluation.complete", fake_complete)
    monkeypatch.setattr("api.evaluation.sandbox.run_test_file", fake_run_file)
    monkeypatch.setattr("api.evaluation.MODELS_DIR", tmp_path)

    data = client.post("/api/evaluation/run", json={
        "model": "qwen-7b-lora", "dataset": "swesmith-v1", "limit": 2,
    }).json()
    assert data["run"]["id"] == "run-0002"
    assert data["instances"] == 2
    assert data["run"]["metrics"]["passAt10"] >= 0

    written = json.loads((tmp_path / "evaluation-runs.json").read_text())
    assert written["runs"][0]["id"] == "run-0002"
