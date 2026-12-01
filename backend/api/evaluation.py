"""Evaluation routes. This screen never computes anything — it reads the JSON the
model track writes (`models/evaluation-runs.json`) and can export a Markdown report.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from config import settings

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
