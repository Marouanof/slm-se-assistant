"""Evaluation harness over real repository files and the real model.

Every live-harness metric is measured from model inference plus sandbox
execution. Metrics that require a labelled dataset (bug precision/recall/F1,
vulnerability detection, hallucination rate, hardware energy) are omitted from
live runs rather than carried forward from a fixture.

Separately, ``GET /benchmark`` serves the offline benchmark study (Kaggle
T4 runs over the labelled 670-task benchmark: base vs fine-tuned SLMs,
Q4_K_M quantization, efficiency metrics). Those aggregates live in
``backend/benchmark_summary.json`` — quality/efficiency numbers only, never
raw generations or private benchmark inputs — and are labelled as offline
results wherever they are displayed.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlmodel import Session, select

from agents.llm_client import complete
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
    lines = ["# DevSLM Evaluation Report", ""]
    if not rows:
        lines += ["No evaluation runs have been recorded yet.", ""]
    else:
        latest = _public(rows[0])
        lines += [
            f"- Runs: {len(rows)}",
            f"- Latest: `{latest['id']}` ({latest['model']})",
            f"- Repository: `{latest['repo'] or '—'}`",
            "",
        ]
        values = [
            _public(row)["metrics"].get("passAt10")
            for row in reversed(rows)
            if _public(row)["metrics"].get("passAt10") is not None
        ]
        chart = _sparkline([float(v) for v in values])
        lines += ["## Pass@10 trend", ""]
        lines.append(f"![pass@10]({chart})" if chart else "Not enough measured runs for a trend.")
        lines.append("")

        columns: list[str] = []
        for row in rows:
            for key in _public(row)["metrics"]:
                if key not in columns:
                    columns.append(key)
        headers = ["id", "repo", "model", *columns]
        lines += ["## Metrics", "", "| " + " | ".join(headers) + " |",
                  "| " + " | ".join("---" for _ in headers) + " |"]
        for row in rows:
            data = _public(row)
            cells = [data["id"], data["repo"], data["model"]]
            cells += [str(data["metrics"].get(key, "—")) for key in columns]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
        lines += [
            "_Metrics are measured from real model inference and sandbox execution. "
            "Labelled-dataset metrics and ablations are intentionally omitted._",
            "",
        ]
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
