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
    assert "No benchmark runs" in resp.text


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
    # Both Qwen sizes, base and fine-tuned, plus the Phi-4-mini pair, are compared.
    families = {m["family"] for m in data["models"]}
    assert families == {"Qwen", "Phi"}
    assert len(data["models"]) == 7
    assert sum(t["n"] for t in data["tasks"]) == 670
    assert data["limitations"], "honesty constraints must be shipped with the numbers"

    by_id = {m["id"]: m for m in data["models"]}
    assert {"phi4-base", "phi4-v3"} <= set(by_id)

    # The final per-task routing recommendation ships with the study.
    routing = data["routing"]
    qo = {r["task"]: r["model"] for r in routing["qualityOptimal"]["rows"]}
    cpu = {r["task"]: r["model"] for r in routing["cpuDeployment"]["rows"]}
    assert qo["code_completion"] == "Phi-4-mini base"
    assert qo["code_generation"] == "Qwen2.5-Coder-3B base"
    assert cpu["code_completion"] == "Qwen2.5-Coder-3B base"
    assert cpu["code_explanation"] == "Qwen2.5-Coder-1.5B SFT v3"

    qwen3_codegen = next(
        t for t in by_id["qwen3-base"]["tasks"] if t["task"] == "code_generation"
    )
    assert qwen3_codegen["n"] == 242
    assert qwen3_codegen["quality"]["passAt1"] == 0.7438
    assert qwen3_codegen["quality"]["compileOk"] == 1.0

    qwen15_testgen = next(
        t for t in by_id["qwen15-v3"]["tasks"] if t["task"] == "unit_test_generation"
    )
    assert qwen15_testgen["quality"]["validSuiteRate"] == 0.5412
    assert qwen15_testgen["quality"]["mutationKillRate"] > 0.9

    # Cost and energy are honestly marked unavailable, never zero.
    assert data["efficiency"]["cost"]["available"] is False
    assert data["efficiency"]["energy"]["available"] is False
    # Context and agent ablations were never run.
    by_kind = {o["kind"]: o for o in data["optimizations"]}
    assert by_kind["context"]["available"] is False
    assert by_kind["agent"]["available"] is False


# --- live benchmark datasets + runner -------------------------------------------


def _write_benchmark_fixture(tmp_path):
    """Tiny 6-task benchmark package (1 row/task) mirroring the real layout."""
    import json as _json

    data_dir = tmp_path / "datasets"
    test_rows = {
        "code_generation": [{"id": "cg1", "task": "code_generation", "input": "def add(a, b):\n    '''Add.'''\n", "evaluation_method": "pass@1", "dataset_source": "fixture"}],
        "code_refactoring": [{"id": "cr1", "task": "code_refactoring", "input": "def double(x):\n    return x + x\n", "evaluation_method": "reference tests", "dataset_source": "fixture"}],
        "unit_test_generation": [{"id": "ut1", "task": "unit_test_generation", "input": "def add(a, b):\n    return a + b\n", "evaluation_method": "pytest validity", "dataset_source": "fixture"}],
        "bug_detection": [{"id": "bd1", "task": "bug_detection", "input": "def f():\n    pass\n", "evaluation_method": "F1", "dataset_source": "fixture"}],
        "code_completion": [{"id": "cc1", "task": "code_completion", "input": "def add(a, b):\n", "evaluation_method": "exact match", "dataset_source": "fixture"}],
        "code_explanation": [{"id": "ce1", "task": "code_explanation", "input": "def add(a, b):\n    return a + b\n", "evaluation_method": "ROUGE-L", "dataset_source": "fixture"}],
    }
    private_rows = {
        "code_generation": [{"id": "cg1", "expected_output": "", "reference_tests": {"kind": "humaneval_plus", "entry_point": "add", "test": "def check(candidate):\n    assert candidate(2, 3) == 5\n    assert candidate(-1, 1) == 0\n"}}],
        "code_refactoring": [{"id": "cr1", "expected_output": None, "reference_tests": {"kind": "mbpp_plus", "entry_point": "double", "test": "assert double(21) == 42\nassert double(0) == 0\n"}, "private_artifacts": {"original_code": "def double(x):\n    return x + x\n"}}],
        "unit_test_generation": [{"id": "ut1", "expected_output": None, "reference_tests": {"kind": "mbpp_plus", "entry_point": "add", "test": ""}, "private_artifacts": {"canonical_solution": "def add(a, b):\n    return a + b\n", "mutants": []}}],
        "bug_detection": [{"id": "bd1", "expected_output": True, "reference_tests": None}],
        "code_completion": [{"id": "cc1", "expected_output": "return a + b", "reference_tests": None}],
        "code_explanation": [{"id": "ce1", "expected_output": "adds two numbers together", "reference_tests": None}],
    }
    for split, rows_by_task in (("test", test_rows), ("private/test", private_rows)):
        directory = data_dir / split
        directory.mkdir(parents=True)
        for task, rows in rows_by_task.items():
            (directory / f"{task}.jsonl").write_text(
                "".join(_json.dumps(r) + "\n" for r in rows)
            )
    return data_dir


def _use_benchmark_fixture(monkeypatch, tmp_path):
    from config import settings

    data_dir = _write_benchmark_fixture(tmp_path)
    monkeypatch.setattr(settings, "benchmark_data_dir", str(data_dir))
    return data_dir


def test_benchmark_datasets_inventory(client, monkeypatch, tmp_path):
    _use_benchmark_fixture(monkeypatch, tmp_path)
    data = client.get("/api/evaluation/benchmark/datasets").json()
    assert data["available"] is True
    assert [t["task"] for t in data["tasks"]] == [
        "code_generation", "code_refactoring", "unit_test_generation",
        "bug_detection", "code_completion", "code_explanation",
    ]
    assert data["totalTestRows"] == 6
    assert all(t["testRows"] == 1 and t["privateRows"] == 1 for t in data["tasks"])


def test_benchmark_datasets_unavailable_without_data(client, monkeypatch, tmp_path):
    from config import settings

    monkeypatch.setattr(settings, "benchmark_data_dir", str(tmp_path / "missing"))
    data = client.get("/api/evaluation/benchmark/datasets").json()
    assert data["available"] is False
    assert data["tasks"] == []


def test_benchmark_scorer_helpers():
    from api.evaluation import _parse_has_bug, _rouge_l

    assert _parse_has_bug('{"has_bug": true}') is True
    assert _parse_has_bug('{"has_bug": false}') is False
    assert _parse_has_bug("no bug found") is False
    assert _parse_has_bug("unparseable prose") is None
    assert _rouge_l("adds two numbers", "adds two numbers") == 1.0
    assert _rouge_l("", "adds two numbers") == 0.0
    assert 0.0 < _rouge_l("adds numbers", "adds two numbers together") < 1.0


def test_benchmark_run_scores_all_six_tasks(client, monkeypatch, tmp_path):
    _use_benchmark_fixture(monkeypatch, tmp_path)

    async def fake_complete(messages, **kwargs):
        prompt = messages[1]["content"]
        if prompt.startswith("Task: bug_detection"):
            text = '{"has_bug": true}'
        elif prompt.startswith("Task: code_completion"):
            text = "return a + b"
        elif prompt.startswith("Task: code_explanation"):
            text = "adds two numbers together"
        elif prompt.startswith("Task: unit_test_generation"):
            text = "```python\ndef test_add():\n    assert add(2, 3) == 5\n```"
        elif prompt.startswith("Task: code_refactoring"):
            text = "```python\ndef double(x):\n    return x * 2\n```"
        else:  # code_generation
            text = "```python\ndef add(a, b):\n    return a + b\n```"
        return {"text": text, "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    monkeypatch.setattr("api.evaluation.complete", fake_complete)
    data = client.post(
        "/api/evaluation/benchmark/run",
        json={"model": "fixture-model", "limitPerTask": 1},
    ).json()
    run = data["run"]
    assert run["dataset"] == "benchmark"
    assert run["model"] == "fixture-model"
    assert run["metrics"]["totalItems"] == 6
    tasks = run["metrics"]["tasks"]
    assert tasks["code_generation"]["quality"] == {"passAt1": 1.0, "compileSuccess": 1.0}
    assert tasks["code_refactoring"]["quality"]["passAt1"] == 1.0
    assert tasks["code_refactoring"]["quality"]["changedRate"] == 1.0
    assert tasks["unit_test_generation"]["quality"]["validSuiteRate"] == 1.0
    assert tasks["unit_test_generation"]["quality"]["syntaxOkRate"] == 1.0
    assert tasks["bug_detection"]["quality"]["f1"] == 1.0
    assert tasks["code_completion"]["quality"]["exactMatch"] == 1.0
    assert tasks["code_explanation"]["quality"]["rougeL"] == 1.0


def test_benchmark_run_subset_and_unknown_task(client, monkeypatch, tmp_path):
    _use_benchmark_fixture(monkeypatch, tmp_path)

    async def fake_complete(messages, **kwargs):
        return {"text": '{"has_bug": false}', "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

    async def fake_available():
        return ["fixture-model"]

    monkeypatch.setattr("api.evaluation.complete", fake_complete)
    monkeypatch.setattr("api.evaluation._available_models", fake_available)
    resp = client.post(
        "/api/evaluation/benchmark/run",
        json={"tasks": ["bug_detection"], "limitPerTask": 1},
    )
    assert resp.status_code == 200
    assert list(resp.json()["run"]["metrics"]["tasks"]) == ["bug_detection"]

    resp = client.post("/api/evaluation/benchmark/run", json={"tasks": ["nope"]})
    assert resp.status_code == 422


def test_benchmark_run_all_models_when_none_selected(client, monkeypatch, tmp_path):
    """No model selection -> every served model gets its own persisted run."""
    _use_benchmark_fixture(monkeypatch, tmp_path)

    async def fake_complete(messages, **kwargs):
        return {"text": '{"has_bug": true}', "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

    async def fake_available():
        return ["model-a", "model-b"]

    monkeypatch.setattr("api.evaluation.complete", fake_complete)
    monkeypatch.setattr("api.evaluation._available_models", fake_available)

    data = client.post(
        "/api/evaluation/benchmark/run",
        json={"tasks": ["bug_detection"], "limitPerTask": 1},
    ).json()
    assert data["models"] == ["model-a", "model-b"]
    assert [r["run"]["model"] for r in data["runs"]] == ["model-a", "model-b"]
    assert data["runs"][0]["run"]["id"] != data["runs"][1]["run"]["id"]
    # Backward-compatible mirror of the first run.
    assert data["run"]["id"] == data["runs"][0]["run"]["id"]
    for entry in data["runs"]:
        assert entry["run"]["metrics"]["tasks"]["bug_detection"]["quality"]["f1"] == 1.0
    listed = client.get("/api/evaluation/runs").json()["runs"]
    bench = [r for r in listed if r["dataset"] == "benchmark" and r["model"] in ("model-a", "model-b")]
    assert len(bench) == 2


def test_benchmark_run_explicit_models_skips_discovery(client, monkeypatch, tmp_path):
    _use_benchmark_fixture(monkeypatch, tmp_path)

    async def fake_complete(messages, **kwargs):
        return {"text": '{"has_bug": true}', "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

    async def exploding_available():
        raise AssertionError("discovery must not be called when models are explicit")

    monkeypatch.setattr("api.evaluation.complete", fake_complete)
    monkeypatch.setattr("api.evaluation._available_models", exploding_available)

    data = client.post(
        "/api/evaluation/benchmark/run",
        json={"models": ["only-this"], "tasks": ["bug_detection"], "limitPerTask": 1},
    ).json()
    assert data["models"] == ["only-this"]
    assert len(data["runs"]) == 1


def test_benchmark_run_503_without_data(client, monkeypatch, tmp_path):
    from config import settings

    monkeypatch.setattr(settings, "benchmark_data_dir", str(tmp_path / "missing"))
    resp = client.post("/api/evaluation/benchmark/run", json={"limitPerTask": 1})
    assert resp.status_code == 503
    assert resp.json()["detail"]["error"]["code"] == "BENCHMARK_DATA_NOT_FOUND"


# --- ablation runner -----------------------------------------------------------


def test_benchmark_ablations_prompt_and_context(client, monkeypatch, tmp_path):
    _use_benchmark_fixture(monkeypatch, tmp_path)

    async def fake_complete(messages, **kwargs):
        prompt = messages[-1]["content"]
        if "bug_detection" in prompt:
            text = '{"has_bug": true}'
        else:
            text = "```python\ndef add(a, b):\n    return a + b\n```"
        return {"text": text, "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    monkeypatch.setattr("api.evaluation.complete", fake_complete)
    data = client.post(
        "/api/evaluation/benchmark/ablations",
        json={
            "model": "fixture-model",
            "ablations": ["prompt", "context"],
            "tasks": ["code_generation", "bug_detection"],
            "limitPerTask": 1,
            "samples": 2,
        },
    ).json()

    run = data["run"]
    assert run["dataset"] == "ablation"
    assert run["metrics"]["samples"] == 2
    abl = data["ablations"]
    assert [a["label"] for a in abl["prompt"]["arms"]] == ["standard", "optimized"]
    assert [a["label"] for a in abl["context"]["arms"]] == ["full", "reduced"]
    assert abl["context"]["arms"][1]["config"]["contextMode"] == "reduced"
    arm = abl["prompt"]["arms"][0]
    assert arm["tasks"]["code_generation"]["quality"]["passAt1"] == 1.0
    assert arm["summary"]["passAt1"] is not None
    # Unknown ablation is rejected.
    assert client.post("/api/evaluation/benchmark/ablations", json={"ablations": ["nope"]}).status_code == 422


def test_benchmark_ablations_identity_needs_variants(client, monkeypatch, tmp_path):
    _use_benchmark_fixture(monkeypatch, tmp_path)

    async def fake_complete(messages, **kwargs):
        return {"text": '{"has_bug": true}', "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

    monkeypatch.setattr("api.evaluation.complete", fake_complete)

    data = client.post(
        "/api/evaluation/benchmark/ablations",
        json={"model": "base-model", "ablations": ["base_vs_sft", "quantization"],
              "tasks": ["bug_detection"], "limitPerTask": 1},
    ).json()
    abl = data["ablations"]
    # Without contrasting model ids the arms are honestly reported as insufficient.
    assert abl["base_vs_sft"]["arms"] == []
    assert abl["quantization"]["arms"] == []
    assert "note" in abl["base_vs_sft"]

    data = client.post(
        "/api/evaluation/benchmark/ablations",
        json={
            "model": "base-model",
            "variants": {"sft": "sft-model", "fp16": "m-fp16", "int8": "m-int8"},
            "ablations": ["base_vs_sft", "quantization"],
            "tasks": ["bug_detection"],
            "limitPerTask": 1,
        },
    ).json()
    abl = data["ablations"]
    assert [a["label"] for a in abl["base_vs_sft"]["arms"]] == ["base", "sft"]
    assert [a["label"] for a in abl["quantization"]["arms"]] == ["fp16", "int8"]
    assert abl["base_vs_sft"]["arms"][1]["config"]["model"] == "sft-model"
    assert abl["base_vs_sft"]["arms"][0]["tasks"]["bug_detection"]["quality"]["f1"] == 1.0


def test_export_includes_benchmark_section(client):
    resp = client.post("/api/evaluation/export")
    assert resp.status_code == 200
    assert "Offline Benchmark (Kaggle T4)" in resp.text
    assert "Qwen2.5-Coder-3B" in resp.text
    assert "Qwen2.5-Coder-1.5B SFT v3" in resp.text
    assert "passAt1" in resp.text
    assert "Inference efficiency" in resp.text
