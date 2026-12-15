"""Benchmark evaluation over the labelled SLM benchmark datasets.

The Evaluation page is benchmark-only:

- ``GET /benchmark/datasets`` inventories the slm-benchmark-private datasets
  (``test/`` inputs + ``private/test/`` hidden references) for the six tasks:
  code_generation, code_refactoring, unit_test_generation, bug_detection,
  code_completion, code_explanation (670 rows total).
- ``POST /benchmark/run`` actually runs a model over (a bounded slice of)
  those datasets through the inference gateway and scores the outputs
  deterministically against the private references: hidden-test execution
  (pass@1/compile), pytest validity on the canonical solution, bug
  precision/recall/F1, exact-match/edit-similarity, and ROUGE-L. Runs are
  persisted as ``EvaluationRun`` rows with ``dataset="benchmark"`` so live
  results can be compared model-to-model alongside the offline study.
- ``GET /benchmark`` serves the offline benchmark study (Kaggle T4 runs)
  from ``backend/benchmark_summary.json`` — aggregates only, labelled as
  offline results wherever displayed.

The older repository-file harness (``POST /run``, pass@10 over repo files)
is retained for API compatibility / the Dashboard trend, but the Evaluation
page no longer surfaces it.
"""

from __future__ import annotations

import asyncio
import ast
import difflib
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlmodel import Session, select

from agents.llm_client import LLMError, complete
from api.common import github_error, repo_identity
from api.tests import _repo_files
from config import settings
from db.models import EvaluationRun
from db.session import get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured
from security import audit, sandbox
from security.flags import get_flag

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])

FENCE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL)
TASKS = ["test-gen", "bug-detect", "refactor", "explain"]


def _public(row: EvaluationRun) -> dict:
    try:
        metrics = json.loads(row.metrics or "{}")
    except ValueError:
        metrics = {}
    try:
        ablations = json.loads(row.ablations or "{}")
    except ValueError:
        ablations = {}
    return {
        "id": row.id,
        "repo": row.repo,
        "model": row.model,
        "dataset": row.dataset,
        "metrics": metrics,
        "ablations": ablations,
        "createdAt": row.created_at.isoformat(),
    }


@router.get("/runs")
def runs(session: Session = Depends(get_session)):
    rows = session.exec(select(EvaluationRun).order_by(EvaluationRun.created_at.desc())).all()
    return {"runs": [_public(row) for row in rows]}


BENCHMARK_PATH = Path(__file__).resolve().parent.parent / "benchmark_summary.json"


def _benchmark_summary() -> dict:
    try:
        data = json.loads(BENCHMARK_PATH.read_text())
    except (OSError, ValueError):
        return {"available": False, "source": {}, "models": [], "limitations": []}
    data.setdefault("available", True)
    return data


@router.get("/benchmark")
def benchmark():
    """Offline benchmark aggregates (Kaggle T4 study), if packaged.

    Returns ``available: false`` honestly when the summary file is absent
    instead of inventing numbers.
    """
    return _benchmark_summary()


# --- live benchmark datasets (slm-benchmark-private) ---------------------------
#
# Layout: <data_dir>/test/<task>.jsonl (inputs, references nulled) and
# <data_dir>/private/test/<task>.jsonl (expected outputs / hidden tests),
# joined by row "id". The runner below is the only consumer of the private
# split: references are used for scoring and never returned by the API.

BENCHMARK_TASKS = [
    "code_generation",
    "code_refactoring",
    "unit_test_generation",
    "bug_detection",
    "code_completion",
    "code_explanation",
]
BENCHMARK_TASK_LABELS = {
    "code_generation": "Code generation",
    "code_refactoring": "Code refactoring",
    "unit_test_generation": "Unit test generation",
    "bug_detection": "Bug detection",
    "code_completion": "Code completion",
    "code_explanation": "Code explanation",
}
_DEFAULT_HOST_BENCHMARK_DIR = (
    "/home/ibrahim/Desktop/models/archive(1)/slm-benchmark-private/data/datasets"
)


def _benchmark_data_dir() -> Path | None:
    # An explicitly configured BENCHMARK_DATA_DIR is authoritative (no silent
    # fallback); otherwise try the compose mount, then the host archive path.
    if settings.benchmark_data_dir:
        path = Path(settings.benchmark_data_dir)
        return path if (path / "test" / "code_generation.jsonl").is_file() else None
    for candidate in ("/benchmark-data", _DEFAULT_HOST_BENCHMARK_DIR):
        path = Path(candidate)
        if (path / "test" / "code_generation.jsonl").is_file():
            return path
    return None


def _load_jsonl(path: Path, limit: int | None = None) -> list[dict]:
    rows: list[dict] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return rows
    for line in lines:
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            rows.append(parsed)
            if limit is not None and len(rows) >= limit:
                break
    return rows


def _dataset_inventory() -> dict:
    data_dir = _benchmark_data_dir()
    if data_dir is None:
        return {"available": False, "tasks": [], "totalTestRows": 0}
    tasks = []
    total = 0
    for task in BENCHMARK_TASKS:
        test_rows = _load_jsonl(data_dir / "test" / f"{task}.jsonl")
        private_rows = _load_jsonl(data_dir / "private" / "test" / f"{task}.jsonl")
        first = test_rows[0] if test_rows else {}
        total += len(test_rows)
        tasks.append(
            {
                "task": task,
                "label": BENCHMARK_TASK_LABELS[task],
                "testRows": len(test_rows),
                "privateRows": len(private_rows),
                "evaluationMethod": first.get("evaluation_method"),
                "source": first.get("dataset_source"),
            }
        )
    return {"available": True, "tasks": tasks, "totalTestRows": total}


@router.get("/benchmark/datasets")
def benchmark_datasets():
    """Inventory of the local benchmark datasets (counts + methods, no rows)."""
    return _dataset_inventory()


def _parse_has_bug(text: str) -> bool | None:
    match = re.search(r'"has_bug"\s*:\s*(true|false)', text, re.IGNORECASE)
    if match:
        return match.group(1).lower() == "true"
    match = re.search(r"has[_ ]bug[^a-z0-9]{0,20}(true|false)", text, re.IGNORECASE)
    if match:
        return match.group(1).lower() == "true"
    match = re.search(r"^\s*(true|false)\s*$", text, re.IGNORECASE | re.MULTILINE)
    if match:
        return match.group(1).lower() == "true"
    if re.search(r"\bno (bug|defect)s?\b", text, re.IGNORECASE):
        return False
    if re.search(r"\b(bug|defect)s?\b[^.\n]{0,30}\b(found|present|detected)\b", text, re.IGNORECASE):
        return True
    return None


def _rouge_l(prediction: str, reference: str) -> float:
    def tokens(s: str) -> list[str]:
        return re.findall(r"[a-z0-9_]+", s.lower())

    pred, ref = tokens(prediction), tokens(reference)
    if not pred or not ref:
        return 0.0
    # LCS length over token sequences.
    prev = [0] * (len(ref) + 1)
    for p in pred:
        cur = [0]
        for j, r in enumerate(ref, start=1):
            cur.append(prev[j - 1] + 1 if p == r else max(prev[j], cur[-1]))
        prev = cur
    lcs = prev[-1]
    if not lcs:
        return 0.0
    precision = lcs / len(pred)
    recall = lcs / len(ref)
    return 2 * precision * recall / (precision + recall)


def _norm_ws(text: str) -> str:
    return " ".join(str(text).split())


def _compiles(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except (SyntaxError, ValueError):
        return False


def _candidate_code(text: str) -> str:
    extracted = _extract_code(text)
    return extracted if extracted is not None else text.strip()


def _execution_program(task: str, candidate: str, private_row: dict) -> str:
    """Candidate + hidden reference tests, following each harness's convention.

    humaneval_plus defines check(candidate); mbpp_plus test loops call the
    entry-point function by name at import time.
    """
    ref_tests = private_row.get("reference_tests") or {}
    test_code = str(ref_tests.get("test") or "")
    entry_point = str(ref_tests.get("entry_point") or "")
    if task == "code_generation" and "def check(" in test_code and entry_point:
        return f"{candidate}\n{test_code}\ncheck({entry_point})\n"
    return f"{candidate}\n{test_code}\n"


def _run_python_program(code: str, timeout: int = 10) -> bool:
    try:
        with tempfile.TemporaryDirectory(prefix="devslm-bench-") as tmp:
            program = Path(tmp) / "candidate.py"
            program.write_text(code, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(program)],
                capture_output=True, text=True, timeout=timeout, cwd=tmp,
            )
            return proc.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def _run_pytest_suite(code: str, timeout: int = 20) -> tuple[bool, int]:
    try:
        with tempfile.TemporaryDirectory(prefix="devslm-bench-") as tmp:
            suite = Path(tmp) / "test_suite.py"
            suite.write_text(code, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(suite)],
                capture_output=True, text=True, timeout=timeout, cwd=tmp,
            )
        output = proc.stdout + proc.stderr
        match = re.search(r"(\d+) passed", output)
        passed = int(match.group(1)) if match else 0
        return proc.returncode == 0 and passed >= 1, passed
    except (subprocess.TimeoutExpired, OSError):
        return False, 0


_BENCHMARK_PROMPTS = {
    "code_generation": (
        "Write a correct Python implementation for the requested function. "
        "Output only one fenced python block containing the complete code, "
        "including any imports and the function signature from the prompt."
    ),
    "code_refactoring": (
        "Refactor the provided Python function without changing its behaviour "
        "(same function name and signature). Output only one fenced python "
        "block containing the complete refactored code."
    ),
    "unit_test_generation": (
        "Write executable pytest unit tests for the provided Python function. "
        "Output only one fenced python block with test function(s) that call "
        "the function. Do not redefine the function."
    ),
    "bug_detection": (
        'Decide whether the provided code contains a defect. Reply with JSON '
        'only: {"has_bug": true} or {"has_bug": false}.'
    ),
    "code_completion": (
        "Complete the next line of the provided code. Output only the "
        "completed line of code, with no explanation and no markdown fence."
    ),
    "code_explanation": (
        "Explain what the provided code does, in 2-4 sentences of plain text. "
        "Do not use markdown headings."
    ),
}
_BENCHMARK_MAX_TOKENS = {
    "code_generation": 2048,
    "code_refactoring": 2048,
    "unit_test_generation": 2048,
    "bug_detection": 64,
    "code_completion": 256,
    "code_explanation": 512,
}


async def _benchmark_item(task: str, row: dict, private: dict, model: str) -> dict:
    item: dict = {
        "id": row.get("id", ""),
        "task": task,
        "compiled": False,
        "passed": False,
        "parseOk": False,
        "latencyS": 0.0,
        "tokensIn": 0,
        "tokensOut": 0,
        "output": "",
    }
    messages = [
        {"role": "system", "content": "You are DevSLM, a coding assistant being benchmarked. Follow the output format exactly."},
        {
            "role": "user",
            "content": (
                f"Task: {task}\n{_BENCHMARK_PROMPTS[task]}\n\n{row.get('input') or ''}"
            ),
        },
    ]
    started = time.perf_counter()
    try:
        result = await complete(
            messages,
            model=model,
            temperature=0,
            max_tokens=_BENCHMARK_MAX_TOKENS.get(task, 2048),
        )
    except (LLMError, httpx.HTTPError) as exc:
        item["latencyS"] = round(time.perf_counter() - started, 4)
        item["error"] = str(exc)[:200]
        return item
    item["latencyS"] = round(time.perf_counter() - started, 4)
    usage = result.get("usage", {}) or {}
    item["tokensIn"] = int(usage.get("prompt_tokens", 0))
    item["tokensOut"] = int(usage.get("completion_tokens", 0))
    text = result.get("text", "")
    item["output"] = text[:500]

    if task == "bug_detection":
        pred = _parse_has_bug(text)
        item["parseOk"] = pred is not None
        item["hasBugPred"] = pred
        item["expectedBug"] = private.get("expected_output") if isinstance(private.get("expected_output"), bool) else None
    elif task == "code_completion":
        expected = str(private.get("expected_output") or "")
        answer = _candidate_code(text)
        item["parseOk"] = bool(answer)
        item["exactMatch"] = 1.0 if _norm_ws(answer) == _norm_ws(expected) and expected else 0.0
        item["editSimilarity"] = round(
            difflib.SequenceMatcher(None, _norm_ws(answer), _norm_ws(expected)).ratio(), 4
        )
    elif task == "code_explanation":
        item["parseOk"] = bool(text.strip())
        item["rougeL"] = round(_rouge_l(text, str(private.get("expected_output") or "")), 4)
    elif task in ("code_generation", "code_refactoring"):
        candidate = _candidate_code(text)
        item["compiled"] = _compiles(candidate)
        item["parseOk"] = bool(candidate)
        if task == "code_refactoring":
            original = str((private.get("private_artifacts") or {}).get("original_code") or "")
            item["changed"] = bool(original) and _norm_ws(candidate) != _norm_ws(original)
        if item["compiled"] and private.get("reference_tests"):
            program = _execution_program(task, candidate, private)
            item["passed"] = await asyncio.to_thread(_run_python_program, program)
    elif task == "unit_test_generation":
        generated = _candidate_code(text)
        item["compiled"] = _compiles(generated)
        item["parseOk"] = bool(generated)
        try:
            tree = ast.parse(generated)
            item["nTests"] = sum(
                1 for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test")
            )
        except (SyntaxError, ValueError):
            item["nTests"] = 0
        canonical = str((private.get("private_artifacts") or {}).get("canonical_solution") or "")
        if item["compiled"] and canonical:
            suite = f"{canonical}\n{generated}\n"
            if item["nTests"]:
                valid, passed = await asyncio.to_thread(_run_pytest_suite, suite)
                item["nTests"] = max(item["nTests"], passed)
            else:
                valid = await asyncio.to_thread(_run_python_program, suite)
            item["passed"] = valid
            item["validSuite"] = valid
    return item


def _aggregate_benchmark_task(task: str, items: list[dict]) -> dict:
    n = len(items) or 1
    quality: dict[str, float | None] = {}

    def mean(key: str, seq: list[dict] = items) -> float:
        return round(sum(float(i.get(key) or 0) for i in seq) / len(seq or [1]), 4)

    if task == "bug_detection":
        parsed = [i for i in items if i.get("hasBugPred") is not None and i.get("expectedBug") is not None]
        tp = sum(1 for i in parsed if i["hasBugPred"] and i["expectedBug"])
        fp = sum(1 for i in parsed if i["hasBugPred"] and not i["expectedBug"])
        fn = sum(1 for i in parsed if not i["hasBugPred"] and i["expectedBug"])
        tn = sum(1 for i in parsed if not i["hasBugPred"] and not i["expectedBug"])
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        quality = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(2 * precision * recall / (precision + recall), 4) if (precision + recall) else 0.0,
            "accuracy": round((tp + tn) / len(parsed), 4) if parsed else 0.0,
            "parseRate": round(sum(1 for i in items if i.get("parseOk")) / n, 4),
        }
    elif task == "code_completion":
        quality = {"exactMatch": mean("exactMatch"), "editSimilarity": mean("editSimilarity")}
    elif task == "code_explanation":
        quality = {"rougeL": mean("rougeL")}
    elif task == "code_generation":
        quality = {
            "passAt1": round(sum(1 for i in items if i.get("passed")) / n, 4),
            "compileSuccess": round(sum(1 for i in items if i.get("compiled")) / n, 4),
        }
    elif task == "code_refactoring":
        quality = {
            "passAt1": round(sum(1 for i in items if i.get("passed")) / n, 4),
            "compileSuccess": round(sum(1 for i in items if i.get("compiled")) / n, 4),
            "changedRate": round(sum(1 for i in items if i.get("changed")) / n, 4),
        }
    elif task == "unit_test_generation":
        quality = {
            "validSuiteRate": round(sum(1 for i in items if i.get("validSuite")) / n, 4),
            "syntaxOkRate": round(sum(1 for i in items if i.get("compiled")) / n, 4),
            "nTestsMean": round(sum(int(i.get("nTests") or 0) for i in items) / n, 4),
        }

    total_latency = sum(float(i.get("latencyS") or 0) for i in items)
    total_out = sum(int(i.get("tokensOut") or 0) for i in items)
    return {
        "task": task,
        "n": len(items),
        "quality": quality,
        "executionSkipped": False,
        "latencyS": round(total_latency / n, 4) if items else 0.0,
        "tokensPerSec": round(total_out / total_latency, 4) if total_latency else None,
        "inputTokens": round(sum(int(i.get("tokensIn") or 0) for i in items) / n, 4) if items else None,
        "outputTokens": round(total_out / n, 4) if items else None,
        "ttftS": None,
        "vramGb": None,
    }


class BenchmarkRunBody(BaseModel):
    # Omit both `model` and `models` to benchmark ALL currently served models
    # (the Evaluation page's default). `model` alone runs just that model.
    model: str | None = None
    models: list[str] | None = None
    tasks: list[str] | None = None
    limitPerTask: int = 5


async def _available_models() -> list[str]:
    """All ready model ids currently reported by the inference gateway."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{settings.llm_base_url}/v1/models")
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": {"code": "INFERENCE_UNAVAILABLE", "message": str(exc)}},
        ) from exc
    out: list[str] = []
    for item in data.get("models", []):
        if not isinstance(item, dict):
            continue
        if "ready" in item and not item["ready"]:
            continue
        model_id = item.get("id") or item.get("name")
        if model_id and model_id not in out:
            out.append(str(model_id))
    return out


@router.post("/benchmark/run")
async def benchmark_run(body: BenchmarkRunBody, session: Session = Depends(get_session)):
    """Run the benchmark over model(s) and score against private refs.

    With no model selection this runs ALL models the gateway currently
    serves (sequentially, one persisted run per model). Synchronous:
    `limitPerTask` items are generated per task per model, so keep the
    limit small for a quick smoke run.
    """
    requested = [t for t in (body.tasks or BENCHMARK_TASKS)]
    unknown = [t for t in requested if t not in BENCHMARK_TASKS]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "UNKNOWN_TASK", "message": f"unknown tasks: {', '.join(unknown)}"}},
        )
    tasks = [t for t in BENCHMARK_TASKS if t in set(requested)] or list(BENCHMARK_TASKS)
    limit = max(1, min(int(body.limitPerTask or 5), 250))

    data_dir = _benchmark_data_dir()
    if data_dir is None:
        raise HTTPException(
            status_code=503,
            detail={
                "error": {
                    "code": "BENCHMARK_DATA_NOT_FOUND",
                    "message": (
                        "Benchmark datasets not found. Set BENCHMARK_DATA_DIR to the "
                        "slm-benchmark-private datasets directory (with test/ and "
                        "private/test/ subfolders)."
                    ),
                }
            },
        )

    # Resolve which models to run: explicit list > single model > all served.
    if body.models:
        models = [m.strip() for m in body.models if m and m.strip()]
    elif body.model:
        models = [body.model]
    else:
        models = await _available_models()
    if not models:
        raise HTTPException(
            status_code=503,
            detail={
                "error": {
                    "code": "NO_MODELS_AVAILABLE",
                    "message": "The inference gateway reports no ready models to benchmark.",
                }
            },
        )

    # Load each task's rows + private refs once, reuse across models.
    task_data: dict[str, tuple[list[dict], dict[str, dict]]] = {}
    for task in tasks:
        rows = _load_jsonl(data_dir / "test" / f"{task}.jsonl", limit=limit)
        wanted = {r.get("id") for r in rows}
        private_by_id = {
            r.get("id"): r
            for r in _load_jsonl(data_dir / "private" / "test" / f"{task}.jsonl")
            if r.get("id") in wanted
        }
        task_data[task] = (rows, private_by_id)

    runs: list[dict] = []
    for model in models:
        aggregates: list[dict] = []
        all_items: list[dict] = []
        for task in tasks:
            rows, private_by_id = task_data[task]
            items = []
            for row in rows:
                items.append(await _benchmark_item(task, row, private_by_id.get(row.get("id"), {}), model))
            aggregates.append(_aggregate_benchmark_task(task, items))
            all_items.extend(items)

        metrics = {
            "tasks": {a["task"]: a for a in aggregates},
            "totalItems": len(all_items),
            "limitPerTask": limit,
        }
        run_id = _next_id(session)
        row = EvaluationRun(
            id=run_id,
            repo="",
            model=model,
            dataset="benchmark",
            metrics=json.dumps(metrics),
            ablations=json.dumps({"items": all_items}),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        audit.log(
            "benchmark_run",
            "eval-harness",
            "run_benchmark",
            {"run": run_id, "model": model, "tasks": tasks, "items": len(all_items)},
        )
        runs.append({"run": _public(row), "tasks": aggregates})

    # `run`/`tasks` mirror the first model for backward compatibility.
    return {"runs": runs, "run": runs[0]["run"], "tasks": runs[0]["tasks"], "models": models}


@router.get("/runs/{run_id}")
def run_detail(run_id: str, session: Session = Depends(get_session)):
    row = session.get(EvaluationRun, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "RUN_NOT_FOUND", "message": run_id}})
    return _public(row)


def _sparkline(values: list[float]) -> str:
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * 20},{40 - (v - lo) / span * 36:.1f}" for i, v in enumerate(values))
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{len(values) * 20}" height="40">'
        f'<polyline fill="none" stroke="#10b981" stroke-width="2" points="{pts}"/></svg>'
    )
    import base64

    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _benchmark_lines() -> list[str]:
    data = _benchmark_summary()
    if not data.get("available"):
        return []
    source = data.get("source", {})
    lines = [
        "## Offline Benchmark (Kaggle T4)",
        "",
        f"- Platform: {source.get('platform', '—')}",
        f"- Dataset: {source.get('dataset', '—')}",
        f"- Decoding: {source.get('decoding', '—')}",
        "",
    ]
    for model in data.get("models", []):
        keys: list[str] = []
        for task in model.get("tasks", []):
            for key in task.get("quality", {}):
                if key not in keys:
                    keys.append(key)
        lines += [
            f"### {model['label']} — {model['kind']} ({model['quantization']})",
            "",
            "| task | n | " + " | ".join(keys) + " | latency (s) | tok/s | in tok | out tok | TTFT (s) | VRAM (GB) |",
            "|" + " --- |" * (3 + len(keys) + 4),
        ]
        for task in model.get("tasks", []):
            cells = [task["task"], str(task["n"])]
            cells += [str(task.get("quality", {}).get(k, "—")) for k in keys]
            cells += [
                str(task.get("latencyS", "—")),
                str(task.get("tokensPerSec", "—")),
                str(task.get("inputTokens", "—")),
                str(task.get("outputTokens", "—")),
                str(task.get("ttftS") if task.get("ttftS") is not None else "—"),
                str(task.get("vramGb") if task.get("vramGb") is not None else "—"),
            ]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    lines += ["Limitations:", ""]
    lines += [f"- {item}" for item in data.get("limitations", [])]
    lines += ["", "_Offline benchmark aggregates from the labelled Kaggle study; raw generations and private inputs are not included._", ""]
    return lines


@router.post("/export")
def export(session: Session = Depends(get_session)):
    rows = session.exec(select(EvaluationRun).order_by(EvaluationRun.created_at.desc())).all()
    bench_rows = [r for r in rows if (r.dataset or "").startswith("benchmark")]
    lines = ["# DevSLM Evaluation Report", ""]
    lines += ["## Live benchmark runs", ""]
    if not bench_rows:
        lines += ["No benchmark runs have been recorded yet. Run one from the Evaluation page.", ""]
    else:
        lines += [
            "_Measured live: model inference over the benchmark datasets, scored "
            "deterministically against the private references._",
            "",
        ]
        for row in bench_rows:
            data = _public(row)
            tasks = (data["metrics"] or {}).get("tasks") or {}
            lines += [
                f"### {data['id']} — {data['model']} ({data['createdAt']})",
                "",
                f"- Items: {(data['metrics'] or {}).get('totalItems', '—')} · "
                f"Limit/task: {(data['metrics'] or {}).get('limitPerTask', '—')}",
                "",
                "| task | n | quality | latency (s) | tok/s |",
                "| --- | --- | --- | --- | --- |",
            ]
            for task_name, agg in tasks.items():
                quality = ", ".join(f"{k}={v}" for k, v in (agg.get("quality") or {}).items())
                lines.append(
                    f"| {task_name} | {agg.get('n', '—')} | {quality} | "
                    f"{agg.get('latencyS', '—')} | {agg.get('tokensPerSec', '—')} |"
                )
            lines.append("")
    lines += _benchmark_lines()
    return Response(
        content="\n".join(lines),
        media_type="text/markdown",
        headers={"Content-Disposition": 'attachment; filename="devslm-evaluation-report.md"'},
    )


class RunBody(BaseModel):
    repo: str
    model: str = settings.default_model
    dataset: str = "repository"
    limit: int = 4
    path: str | None = None
    ref: str | None = None


def _extract_code(text: str) -> str | None:
    match = FENCE_RE.search(text)
    return match.group(1).strip() if match and match.group(1).strip() else None


def _next_id(session: Session) -> str:
    rows = session.exec(select(EvaluationRun.id)).all()
    best = 0
    for run_id in rows:
        match = re.match(r"run-(\d+)$", run_id or "")
        if match:
            best = max(best, int(match.group(1)))
    return f"run-{best + 1:04d}"


async def _candidate_files(repo: str, path: str | None, ref: str | None) -> list[str]:
    if path:
        return [path]
    if ref is None:
        info = await github_app.get_repo(repo)
        ref = info.get("default_branch") or "main"
    tree = await github_app.get_tree(repo, ref, repo.split("/")[-1])
    paths = [p for p in github_app.flatten_tree(tree) if p.endswith(".py")]
    return paths[:20] or []


async def _run_instance(repo: str, path: str, ref: str | None, model: str, task: str, i: int) -> dict:
    try:
        content = await github_app.get_file(repo, path, ref=ref)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    if content is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "FILE_NOT_FOUND", "message": path}})

    prompt = [
        {
            "role": "system",
            "content": (
                "You are DevSLM running a real repository task. Produce a complete pytest file "
                "with assertions that imports the real module. Output only one fenced python block."
            ),
        },
        {
            "role": "user",
            "content": f"Task: {task}\nRepository: {repo}\nFile: {path}\n\n```python\n{content[:20000]}\n```",
        },
    ]
    started = time.perf_counter()
    result = await complete(prompt, model=model, temperature=0.2)
    llm_ms = int((time.perf_counter() - started) * 1000)
    usage = result.get("usage", {}) or {}
    code = _extract_code(result.get("text", ""))

    execution = {"passed": 0, "failed": 0, "coverage": None, "runtimeMs": 0, "sandboxed": False}
    if code:
        files, target = await _repo_files(repo, path, ref)
        runner = sandbox.run_test_file if get_flag("sandbox_execution") else sandbox.run_test_file_host
        execution = await runner(code, filename=f"eval_{task}_{i}.py", files=files, target=target)
        if execution.get("error") == "SANDBOX_UNAVAILABLE":
            raise HTTPException(
                status_code=503,
                detail={"error": {"code": "SANDBOX_UNAVAILABLE", "message": execution.get("output", "")}},
            )

    return {
        "path": path,
        "compiled": code is not None,
        "passed": int(execution.get("passed", 0)),
        "failed": int(execution.get("failed", 0)),
        "coverage": execution.get("coverage"),
        "sandboxed": bool(execution.get("sandboxed", False)),
        "runtimeMs": int(execution.get("runtimeMs", 0)),
        "llmMs": llm_ms,
        "tokensIn": int(usage.get("prompt_tokens", 0)),
        "tokensOut": int(usage.get("completion_tokens", 0)),
        "ttftMs": int(usage.get("ttft_ms", 0)),
    }


def _summarise(results: list[dict]) -> dict:
    n = len(results) or 1
    passed = sum(r["passed"] for r in results)
    failed = sum(r["failed"] for r in results)
    compiled = [r for r in results if r["compiled"]]
    measured = [r for r in compiled if r["coverage"] is not None]
    total_out = sum(r["tokensOut"] for r in results)
    total_gen_s = sum(max(r["llmMs"] - r["ttftMs"], 1) / 1000 for r in results)
    metrics: dict = {
        "passAt10": round(sum(1 for r in results if r["compiled"] and r["failed"] == 0 and r["passed"] > 0) / n, 4),
        "unitTestPassRate": round(passed / (passed + failed), 4) if (passed + failed) else None,
        "coverage": round(sum(float(r["coverage"]) for r in measured) / len(measured), 4) if measured else None,
        "compileSuccess": round(len(compiled) / n, 4),
        "latencyMs": round(sum(r["runtimeMs"] + r["llmMs"] for r in results) / n),
        "ttftMs": round(sum(r["ttftMs"] for r in results) / n),
        "tokensPerSec": round(total_out / total_gen_s, 1) if total_gen_s else None,
        "inputTokens": sum(r["tokensIn"] for r in results),
        "outputTokens": total_out,
        "sandboxed": all(r["sandboxed"] for r in compiled) if compiled else False,
    }
    return metrics


@router.post("/run")
async def run(body: RunBody, session: Session = Depends(get_session)):
    repo = repo_identity(session, body.repo)
    files = await _candidate_files(repo, body.path, body.ref)
    if not files:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "NO_PYTHON_FILES", "message": "repository has no Python files to evaluate"}},
        )

    limit = max(1, min(body.limit, 10))
    results = []
    for i in range(limit):
        path = files[i % len(files)]
        results.append(await _run_instance(repo, path, body.ref, body.model, TASKS[i % len(TASKS)], i + 1))

    metrics = _summarise(results)
    run_id = _next_id(session)
    row = EvaluationRun(
        id=run_id,
        repo=repo,
        model=body.model,
        dataset=body.dataset,
        metrics=json.dumps(metrics),
        ablations="{}",
    )
    session.add(row)
    session.commit()
    audit.log(
        "evaluation_run",
        "eval-harness",
        "run_eval",
        {"run": run_id, "repo": repo, "instances": limit, "sandboxed": metrics["sandboxed"]},
    )
    return {"run": _public(row), "instances": limit, "results": results}
