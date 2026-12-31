"""Build the public full prompt A/B report from the Kaggle aggregate summary.

The Kaggle notebook writes ``prompt_ab_full_summary.json`` next to the raw
generations. Raw generations and private test inputs stay in the Kaggle working
tree. This script copies only the aggregate JSON into the public report tree and
renders a Markdown table with the paired deltas and bootstrap confidence
intervals.

Usage:
    python build_prompt_ab_report.py \
        --summary-json C:/temp/prompt_ab_full_summary.json \
        --output-json ../../current/optimization/prompt_ab_full.json \
        --output-md ../../current/optimization/prompt_ab_full.md
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PRIMARY_METRIC = {
    "code_generation": "pass@1",
    "bug_detection": "accuracy",
    "code_completion": "exact_match",
    "code_refactoring": "pass@1",
    "code_explanation": "headings_ok",
    "unit_test_generation": "valid_and_kill_all",
}

# The per-variant summary uses rate-suffixed names; the paired comparison
# stores the raw metric names above.
PROFILE_PRIMARY_METRIC = {
    "code_generation": "pass@1",
    "bug_detection": "accuracy",
    "code_completion": "exact_match_rate",
    "code_refactoring": "pass@1",
    "code_explanation": "headings_ok_rate",
    "unit_test_generation": "valid_and_kill_all_rate",
}

SECONDARY_METRICS = {
    "code_completion": ["edit_similarity"],
    "code_explanation": ["rouge_l"],
    "unit_test_generation": ["valid_suite"],
}

TASK_ORDER = [
    "code_generation",
    "bug_detection",
    "code_completion",
    "code_refactoring",
    "code_explanation",
    "unit_test_generation",
]

EXPECTED_N = {
    "code_generation": 242,
    "bug_detection": 100,
    "code_completion": 83,
    "code_refactoring": 60,
    "code_explanation": 100,
    "unit_test_generation": 85,
}


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _pct(value: Any) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.2f}%"


def _decision(comparison: dict[str, Any]) -> str:
    task = comparison["task"]
    primary = comparison["metrics"].get(PRIMARY_METRIC[task])
    if not primary:
        return "no_primary_metric"

    current = comparison.get("input_tokens")
    concise = comparison.get("concise_input_tokens")
    reduction = None
    if current:
        reduction = (current - concise) / current if concise is not None else None

    output_current = comparison.get("output_tokens")
    output_concise = comparison.get("concise_output_tokens")
    output_increase = None
    if output_current:
        output_increase = (output_concise - output_current) / output_current

    latency_current = comparison.get("latency_s")
    latency_concise = comparison.get("concise_latency_s")
    latency_increase = None
    if latency_current:
        latency_increase = (latency_concise - latency_current) / latency_current

    delta = primary["delta"]
    ci_low = primary["ci95_low"]
    ci_high = primary["ci95_high"]

    if delta is not None and delta < -0.02 and ci_high is not None and ci_high < 0:
        return "reject_quality_regression"
    if output_increase is not None and output_increase > 0.10:
        return "reject_output_cost_increase"
    if latency_increase is not None and latency_increase > 0.10:
        return "reject_latency_increase"
    if reduction is not None and reduction >= 0.10:
        if delta is None or delta >= -0.02:
            return "candidate_adopt"
        return "hold_small_quality_drop"
    return "hold_small_token_saving"


def _format_metrics(metrics: dict[str, dict[str, Any]], task: str) -> str:
    names = [PRIMARY_METRIC[task], *SECONDARY_METRICS.get(task, [])]
    parts = []
    for name in names:
        if name not in metrics:
            continue
        item = metrics[name]
        parts.append(
            f"{name} {_fmt(item.get('current_mean'))}→{_fmt(item.get('concise_mean'))} "
            f"(Δ {_fmt(item.get('delta'))}, CI [{_fmt(item.get('ci95_low'))}, "
            f"{_fmt(item.get('ci95_high'))}])"
        )
    return "; ".join(parts)


def _completeness(summary: dict[str, Any]) -> tuple[bool, list[str]]:
    issues: list[str] = []
    for profile in summary.get("profiles", []):
        variant = profile.get("variant")
        for task, expected in EXPECTED_N.items():
            metrics = (profile.get("metrics") or {}).get(task)
            if not metrics:
                continue
            if metrics.get("n") != expected:
                issues.append(
                    f"`{variant}`/`{task}`: n={metrics.get('n')} expected={expected}"
                )
            if metrics.get("errors"):
                issues.append(
                    f"`{variant}`/`{task}`: {metrics.get('errors')} generation errors"
                )
    return not issues, issues


def build_markdown(summary: dict[str, Any]) -> str:
    created = summary.get("created_utc") or datetime.now(timezone.utc).isoformat()
    complete, issues = _completeness(summary)
    status = "complete" if complete else "partial or incomplete"
    lines: list[str] = []
    lines.append("# Full prompt A/B — current vs concise (Q4_K_M, Kaggle T4)")
    lines.append("")
    lines.append(
        f"**Status: {status}.** Full 670-example A/B on the routed Q4_K_M "
        "deployment models. The same examples, seed and generation settings "
        "were used for both variants. Raw generations are not committed; this "
        "report contains aggregates only. No canonical prompt was changed."
    )
    lines.append("")
    if issues:
        lines.append("Completeness issues:")
        lines.append("")
        for issue in issues:
            lines.append(f"- {issue}")
        lines.append("")
    lines.append(f"Generated: `{created}`")
    lines.append("")
    lines.append("## Setup")
    lines.append("")
    lines.append("- Models: 3B base Q4_K_M for `code_generation`, `bug_detection`, `code_completion`; 1.5B SFT v3 Q4_K_M for `code_refactoring`, `code_explanation`, `unit_test_generation`.")
    lines.append("- Variants: canonical prompt (`current`) and concise candidate (`concise`).")
    lines.append("- Generation: greedy, `max_new_tokens=512`, `num_ctx=8192`, same private tests and sandbox.")
    lines.append("- The paired confidence interval is a percentile bootstrap over examples, 2,000 resamples.")
    lines.append("")
    lines.append("## Per-variant quality")
    lines.append("")
    lines.append("| Variant | Task | n | Errors | Prompt tokens | Output tokens | Latency s | Quality |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---|")
    for profile in summary.get("profiles", []):
        for task in TASK_ORDER:
            metrics = (profile.get("metrics") or {}).get(task)
            if not metrics:
                continue
            quality_name = PROFILE_PRIMARY_METRIC[task]
            quality = metrics.get(quality_name)
            lines.append(
                "| `{}` | `{}` | {} | {} | {} | {} | {} | {} |".format(
                    profile.get("variant"),
                    task,
                    _fmt(metrics.get("n")),
                    _fmt(metrics.get("errors")),
                    _fmt(metrics.get("input_tokens_mean"), 1),
                    _fmt(metrics.get("output_tokens_mean"), 1),
                    _fmt(metrics.get("latency_s_mean"), 3),
                    f"{quality_name}={_fmt(quality)}",
                )
            )
    lines.append("")
    lines.append("## Paired deltas")
    lines.append("")
    lines.append(
        "Positive quality deltas favour the concise prompt. Negative token and "
        "latency deltas mean the concise prompt is cheaper. The confidence "
        "interval is on the paired quality delta."
    )
    lines.append("")
    lines.append("| Task | n pairs | Prompt token Δ | Output token Δ | Latency Δ s | Quality delta (95% CI) | Decision |")
    lines.append("|---|---:|---:|---:|---:|---|---|")
    comparisons = sorted(
        summary.get("comparisons", []),
        key=lambda item: TASK_ORDER.index(item["task"]) if item.get("task") in TASK_ORDER else 99,
    )
    for comparison in comparisons:
        task = comparison["task"]
        lines.append(
            "| `{}` | {} | {} | {} | {} | {} | `{}` |".format(
                task,
                _fmt(comparison.get("n_pairs")),
                _fmt(comparison.get("input_token_delta"), 1),
                _fmt(comparison.get("output_token_delta"), 1),
                _fmt(comparison.get("latency_delta_s"), 3),
                _format_metrics(comparison.get("metrics") or {}, task),
                _decision(comparison),
            )
        )
    lines.append("")
    lines.append("## Decision rule")
    lines.append("")
    lines.append("- `reject_quality_regression`: primary quality delta below `-0.02` with a 95% CI entirely below zero.")
    lines.append("- `reject_output_cost_increase` / `reject_latency_increase`: more than 10% more output tokens or latency.")
    lines.append("- `candidate_adopt`: at least a 10% prompt-token reduction, no quality drop below `-0.02`, and no cost increase.")
    lines.append("- `hold_*`: the evidence does not satisfy the adoption rule.")
    lines.append("")
    lines.append("These are decision aids, not an automatic adoption. The canonical prompts remain frozen for the demo.")
    lines.append("")
    lines.append("## Limitations")
    lines.append("")
    lines.append("- One greedy sample per example; no sampling variance.")
    lines.append("- The explanation primary metric (heading compliance) is saturated at `1.0` for both variants. The significant ROUGE-L drop on `code_explanation` is the stronger quality signal and argues against adoption even though the heading guardrail passes.")
    lines.append("- `bug_detection` accuracy is near chance for both variants (`0.49`), and its paired CI is wide (`[-0.13, +0.13]`). Its `candidate_adopt` decision is therefore cost-only, not evidence of preserved quality.")
    lines.append("- The completion exact-match metric is sparse; edit similarity is reported as a secondary signal.")
    lines.append("- Refactoring pass@1 measures behaviour preservation, not refactoring quality; the model can return a no-op. The one-example drop is within noise.")
    lines.append("- The output-token guard is conservative: it rejects a variant whose decode output grows even when prompt tokens fall. It is not a total-cost calculation; the per-task latency column is the measured check.")
    lines.append("- The Kaggle T4 numbers are not laptop CPU latency.")
    lines.append("- Raw generations and private test data remain outside the repository.")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary-json", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    args = parser.parse_args()

    summary = json.loads(args.summary_json.read_text(encoding="utf-8"))
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(build_markdown(summary), encoding="utf-8")
    print(f"Wrote {args.output_json}")
    print(f"Wrote {args.output_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
