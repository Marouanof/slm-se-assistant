"""Evaluation routes.

`GET /runs` reads the JSON the model track writes (`models/evaluation-runs.json`).
`POST /run` is the real harness: it asks the (mock) inference server to solve each
dataset instance, executes whatever code the model returns inside the Docker
sandbox, and writes a fresh run whose metrics are derived from that execution.
Only the fixture numbers that genuinely require the teammate's labelled dataset
(the semantic-quality and hardware metrics) are carried over from the prior run.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from agents.llm_client import complete
from config import settings
from security import audit, sandbox

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])

MODELS_DIR = Path(settings.models_dir)

METRIC_ORDER = [
    "passAt10", "unitTestPassRate", "coverage", "bugPrecision", "bugRecall", "bugF1",
    "vulnDetection", "compileSuccess", "hallucinationRate", "latencyMs", "ttftMs",
    "tokensPerSec", "inputTokens", "outputTokens", "costPerTask", "vramGB", "energyWh",
]


def _runs() -> list[dict]:
    path = MODELS_DIR / "evaluation-runs.json"
    if not path.exists():
        fixtures = Path(__file__).resolve().parent.parent.parent / "mock-llm" / "fixtures" / "evaluation-runs.json"
        return json.loads(fixtures.read_text())["runs"]
    return json.loads(path.read_text())["runs"]


@router.get("/runs")
def runs():
    return {"runs": _runs()}


@router.get("/runs/{run_id}")
def run_detail(run_id: str):
    for r in _runs():
        if r["id"] == run_id:
            return r
    raise HTTPException(status_code=404, detail={"error": {"code": "RUN_NOT_FOUND", "message": run_id}})


def _sparkline(values: list[float]) -> str:
    """Tiny inline SVG as a data URI so the exported .md renders a chart."""
    if not values:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * 20},{40 - (v - lo) / span * 36:.1f}" for i, v in enumerate(values))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{len(values) * 20}" height="40">'
           f'<polyline fill="none" stroke="#10b981" stroke-width="2" points="{pts}"/></svg>')
    import base64

    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


@router.post("/export")
def export():
    runs_data = _runs()
    latest = runs_data[0]
    lines: list[str] = ["# DevSLM Evaluation Report", ""]
    lines += [f"- Dataset: `{latest['dataset']}`", f"- Models: {len(runs_data)} runs", f"- Latest: `{latest['id']}` ({latest['model']})", ""]

    lines += ["## Pass@10 trend", "", f"![pass@10]({_sparkline([r['metrics']['passAt10'] for r in reversed(runs_data)])})", ""]

    lines += ["## Ablation", "", "| Ablation | Before | After | Δ |", "| --- | ---: | ---: | ---: |"]
    for name, a in latest["ablations"].items():
        lines.append(f"| {name} | {a['before']} | {a['after']} | {a['deltaPct']}% |")
    lines.append("")

    cols = ["id", "model", "passAt10", "ttftMs", "tokensPerSec", "costPerTask"]
    lines += ["## Metrics", "", "| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for r in runs_data:
        m = r["metrics"]
        lines.append(f"| {r['id']} | {r['model']} | {m['passAt10']} | {m['ttftMs']} | {m['tokensPerSec']} | {m['costPerTask']} |")
    lines.append("")

    body = "\n".join(lines)
    return Response(
        content=body,
        media_type="text/markdown",
        headers={"Content-Disposition": 'attachment; filename="devslm-evaluation-report.md"'},
    )


# --------------------------------------------------------------------------------------
# POST /run — the real evaluation harness
# --------------------------------------------------------------------------------------

# The benchmark's task mix (see models/benchmark.json).
TASKS = ["code-gen", "completion", "bug-detect", "explain", "refactor", "test-gen"]

# $ per 1K tokens — the fixture cost model behind costPerTask.
PRICE_IN_PER_1K = 0.0004
PRICE_OUT_PER_1K = 0.0016

# Metrics that need the teammate's labelled dataset / hardware telemetry. The model
# track owns these; the harness carries them forward from the prior run.
CARRIED = [
    "bugPrecision", "bugRecall", "bugF1", "vulnDetection", "hallucinationRate",
    "vramGB", "energyWh",
]

FENCE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL)


class RunBody(BaseModel):
    model: str = "qwen-7b-lora"
    dataset: str = "swesmith-v1"
    limit: int = 10


def _extract_code(text: str) -> str | None:
    match = FENCE_RE.search(text)
    if not match:
        return None
    return match.group(1).strip() or None


def _next_id(runs_data: list[dict]) -> str:
    best = 0
    for r in runs_data:
        match = re.match(r"run-(\d+)$", r.get("id", ""))
        if match:
            best = max(best, int(match.group(1)))
    return f"run-{best + 1:04d}"


async def _run_instance(model: str, dataset: str, task: str, i: int) -> dict:
    """Solve one dataset instance: call the model, execute its code in the sandbox."""
    prompt = [
        {"role": "system", "content": f"You are DevSLM solving a {task} task from {dataset}."},
        {"role": "user", "content": (
            f"Instance {i}: {task}. Produce the pytest tests (with assertions) and the "
            "coverage they should reach for the target module."
        )},
    ]
    started = time.perf_counter()
    result = await complete(prompt, model=model, temperature=0.2)
    llm_ms = int((time.perf_counter() - started) * 1000)
    usage = result.get("usage", {}) or {}
    code = _extract_code(result.get("text", ""))

    run = {"passed": 0, "failed": 0, "coverage": 0.0, "runtimeMs": 0, "sandboxed": False}
    if code:
        run = await sandbox.run_test_file(code, filename=f"eval_{task}_{i}.py")

    return {
        "compiled": code is not None,
        "passed": int(run.get("passed", 0)),
        "failed": int(run.get("failed", 0)),
        "coverage": float(run.get("coverage", 0.0)),
        "sandboxed": bool(run.get("sandboxed", False)),
        "runtimeMs": int(run.get("runtimeMs", 0)),
        "llmMs": llm_ms,
        "tokensIn": int(usage.get("prompt_tokens", 0)),
        "tokensOut": int(usage.get("completion_tokens", 0)),
        "ttftMs": int(usage.get("ttft_ms", 0)),
    }


def _summarise(results: list[dict], base: dict) -> dict:
    n = len(results) or 1
    passed = sum(r["passed"] for r in results)
    failed = sum(r["failed"] for r in results)
    compiled = [r for r in results if r["compiled"]]
    total_out = sum(r["tokensOut"] for r in results)
    total_gen_s = sum(max(r["llmMs"] - r["ttftMs"], 1) / 1000 for r in results)
    cost = sum(
        r["tokensIn"] / 1000 * PRICE_IN_PER_1K + r["tokensOut"] / 1000 * PRICE_OUT_PER_1K
        for r in results
    )

    metrics = {
        "passAt10": round(sum(1 for r in results if r["compiled"] and r["failed"] == 0 and r["passed"] > 0) / n, 4),
        "unitTestPassRate": round(passed / (passed + failed), 4) if (passed + failed) else 0.0,
        "coverage": round(sum(r["coverage"] for r in compiled) / len(compiled), 4) if compiled else 0.0,
        "compileSuccess": round(len(compiled) / n, 4),
        "latencyMs": round(sum(r["runtimeMs"] + r["llmMs"] for r in results) / n),
        "ttftMs": round(sum(r["ttftMs"] for r in results) / n),
        "tokensPerSec": round(total_out / total_gen_s, 1) if total_gen_s else 0.0,
        "inputTokens": sum(r["tokensIn"] for r in results),
        "outputTokens": total_out,
        "costPerTask": round(cost / n, 4),
    }
    for key in CARRIED:
        metrics[key] = base.get(key, 0.0)
    return metrics


@router.post("/run")
async def run(body: RunBody):
    """Run the evaluation harness over the dataset and persist a fresh run."""
    runs_data = _runs()
    base_metrics = runs_data[0]["metrics"] if runs_data else {}
    base_ablations = runs_data[0]["ablations"] if runs_data else {}

    limit = max(1, min(body.limit, 24))
    results = [
        await _run_instance(body.model, body.dataset, TASKS[i % len(TASKS)], i + 1)
        for i in range(limit)
    ]

    new_run = {
        "id": _next_id(runs_data),
        "model": body.model,
        "dataset": body.dataset,
        "metrics": _summarise(results, base_metrics),
        "ablations": base_ablations,
        "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    payload = {"runs": [new_run, *runs_data][:20]}
    (MODELS_DIR / "evaluation-runs.json").write_text(json.dumps(payload, indent=2))
    executed = [r for r in results if r["compiled"]]
    audit.log("evaluation_run", "eval-harness", "run_eval",
              {"run": new_run["id"], "dataset": body.dataset, "instances": limit,
               "sandboxed": bool(executed) and all(r["sandboxed"] for r in executed)})
    return {"run": new_run, "instances": limit}
