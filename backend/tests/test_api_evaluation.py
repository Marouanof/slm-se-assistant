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


# --- offline benchmark summary (Kaggle T4 study) ------------------------------------------


def test_benchmark_summary_serves_offline_study(client):
    data = client.get("/api/evaluation/benchmark").json()
    assert data["available"] is True
    assert [m["id"] for m in data["models"]] == [
        "phi-4-mini", "qwen3-base-q4km", "qwen15-sft-v3-q4km",
    ]
    assert data["limitations"], "honesty constraints must be shipped with the numbers"

    by_id = {m["id"]: m for m in data["models"]}

    qwen3_codegen = next(
        t for t in by_id["qwen3-base-q4km"]["tasks"] if t["task"] == "code_generation"
    )
    assert qwen3_codegen["n"] == 242
    assert qwen3_codegen["quality"]["passAt1"] == 0.7355
    assert qwen3_codegen["quality"]["compileSuccess"] == 0.9959
    assert qwen3_codegen["tokensPerSec"] > 60

    qwen15_testgen = next(
        t for t in by_id["qwen15-sft-v3-q4km"]["tasks"]
        if t["task"] == "unit_test_generation"
    )
    assert qwen15_testgen["quality"]["validAndKillAllRate"] == 0.5059
    assert qwen15_testgen["quality"]["mutationKillRate"] > 0.9

    # Phi-4-mini was scored static-only: no executed pass@1 may be invented.
    phi_codegen = next(
        t for t in by_id["phi-4-mini"]["tasks"] if t["task"] == "code_generation"
    )
    assert phi_codegen["executionSkipped"] is True
    assert "passAt1" not in phi_codegen["quality"]
    assert phi_codegen["quality"]["compileSuccess"] == 1.0

    phi_bug = next(
        t for t in by_id["phi-4-mini"]["tasks"] if t["task"] == "bug_detection"
    )
    assert phi_bug["quality"]["precision"] == 0.6129
    assert phi_bug["quality"]["f1"] == 0.4691


def test_export_includes_benchmark_section(client):
    resp = client.post("/api/evaluation/export")
    assert resp.status_code == 200
    assert "Offline Benchmark (Kaggle T4)" in resp.text
    assert "Phi-4-mini-instruct" in resp.text
    assert "Qwen2.5-Coder-1.5B SFT-v3" in resp.text
    assert "passAt1" in resp.text
