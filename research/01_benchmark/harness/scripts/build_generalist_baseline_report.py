"""Build the public generalist-baseline report from Kaggle aggregate summaries.

Compares the Qwen2.5-7B-Instruct Q4_K_M generalist baseline with the routed
Q4_K_M SLM runs on the six tasks. Raw generations and private tests stay in the
Kaggle working tree; only aggregates are copied into the report tree.

Usage:
    python build_generalist_baseline_report.py \
        --generalist-json C:/temp/baseline_generalist_summary.json \
        --reference-json ../../current/quantization/q4_eval_summary.json \
        --output-json ../../current/baseline_generalist/generalist_baseline.json \
        --output-md ../../current/baseline_generalist/generalist_baseline.md
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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

PRIMARY_METRIC = {
    "code_generation": "pass@1",
    "bug_detection": "accuracy",
    "code_completion": "exact_match_rate",
    "code_refactoring": "pass@1",
    "code_explanation": "headings_ok_rate",
    "unit_test_generation": "valid_and_kill_all_rate",
}


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _profile_metrics(summary: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for profile in summary.get("profiles", []):
        for task, metrics in (profile.get("metrics") or {}).items():
            out[task] = {
                "profile": profile.get("profile"),
                "model_id": profile.get("model_id"),
                "short": profile.get("short"),
                "quantization": profile.get("quantization"),
                "metrics": metrics,
            }
    return out


def _completeness(
    generalist: dict[str, Any],
    reference: dict[str, Any],
) -> list[str]:
    issues: list[str] = []
    for label, summary in (("generalist", generalist), ("reference", reference)):
        metrics_by_task = _profile_metrics(summary)
        for task, expected in EXPECTED_N.items():
            item = metrics_by_task.get(task)
            if item is None:
                issues.append(f"`{label}`/`{task}`: missing")
                continue
            metrics = item["metrics"]
            if metrics.get("n") != expected:
                issues.append(
                    f"`{label}`/`{task}`: n={metrics.get('n')} expected={expected}"
                )
            if metrics.get("errors"):
                issues.append(
                    f"`{label}`/`{task}`: {metrics.get('errors')} generation errors"
                )
    return issues


def _delta(generalist: Any, reference: Any) -> Any:
    if generalist is None or reference is None:
        return None
    if isinstance(generalist, (int, float)) and isinstance(reference, (int, float)):
        return round(generalist - reference, 4)
    return None


def build_markdown(generalist: dict[str, Any], reference: dict[str, Any]) -> str:
    created = generalist.get("created_utc") or datetime.now(timezone.utc).isoformat()
    issues = _completeness(generalist, reference)
    status = "complete" if not issues else "partial or incomplete"
    gen_by_task = _profile_metrics(generalist)
    ref_by_task = _profile_metrics(reference)

    lines: list[str] = []
    lines.append("# Generalist baseline — Qwen2.5-7B-Instruct Q4_K_M")
    lines.append("")
    lines.append(
        f"**Status: {status}.** Full six-task comparison between a larger "
        "general-purpose model and the routed Q4_K_M SLM profiles. This is a "
        "cost/quality reference, not a routing candidate. Raw generations and "
        "private tests are not committed."
    )
    lines.append("")
    lines.append(f"Generated: `{created}`")
    lines.append("")
    if issues:
        lines.append("Completeness issues:")
        lines.append("")
        for issue in issues:
            lines.append(f"- {issue}")
        lines.append("")
    lines.append("## Setup")
    lines.append("")
    lines.append(
        "- Generalist: `Qwen2.5-7B-Instruct`, Q4_K_M GGUF, canonical prompts, "
        "all six tasks."
    )
    lines.append(
        "- Reference: routed Q4_K_M deployment — 3B base for `code_generation`, "
        "`bug_detection`, `code_completion`; 1.5B SFT v3 for `code_refactoring`, "
        "`code_explanation`, `unit_test_generation`."
    )
    lines.append("- Same private tests and isolated sandbox; greedy decoding.")
    lines.append(
        "- Both sides are Q4_K_M, but tokenizers and chat templates differ; "
        "token counts and latency are not perfectly matched."
    )
    lines.append("")
    lines.append("## Primary metrics")
    lines.append("")
    lines.append(
        "Δ = generalist − SLM reference. Positive quality Δ means the generalist "
        "is better; positive latency Δ means the generalist is slower."
    )
    lines.append("")
    lines.append(
        "| Task | n | SLM | Generalist | Quality Δ (gen − SLM) | SLM latency s | "
        "Generalist latency s | Latency Δ s (gen − SLM) |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for task in TASK_ORDER:
        gen = gen_by_task.get(task)
        ref = ref_by_task.get(task)
        if not gen or not ref:
            continue
        metric = PRIMARY_METRIC[task]
        gm = gen["metrics"]
        rm = ref["metrics"]
        gq = gm.get(metric)
        rq = rm.get(metric)
        lines.append(
            "| `{}` | {} | {} | {} | {} | {} | {} | {} |".format(
                task,
                _fmt(gm.get("n")),
                _fmt(rq),
                _fmt(gq),
                _fmt(_delta(gq, rq)),
                _fmt(rm.get("latency_s_mean"), 3),
                _fmt(gm.get("latency_s_mean"), 3),
                _fmt(_delta(gm.get("latency_s_mean"), rm.get("latency_s_mean")), 3),
            )
        )
    lines.append("")
    lines.append("## Secondary metrics")
    lines.append("")
    lines.append(
        "The primary metric is not sufficient for every task. These stored "
        "signals show where the headline number hides a different trade-off."
    )
    lines.append("")
    lines.append("| Task | Metric | SLM | Generalist | Δ (gen − SLM) |")
    lines.append("|---|---|---:|---:|---:|")
    secondary = [
        ("code_generation", [("compile_rate", "compile rate")]),
        (
            "bug_detection",
            [
                ("f1", "F1"),
                ("precision", "precision"),
                ("recall", "recall"),
                ("parse_rate", "parse rate"),
            ],
        ),
        ("code_completion", [("edit_similarity_mean", "edit similarity")]),
        (
            "code_refactoring",
            [("compile_rate", "compile rate"), ("changed_rate", "changed rate")],
        ),
        (
            "code_explanation",
            [("rouge_l_mean", "ROUGE-L"), ("headings_ok_rate", "headings OK")],
        ),
        (
            "unit_test_generation",
            [
                ("valid_suite_rate", "valid suite"),
                ("mutation_kill_rate_aggregate", "mutation kill (aggregate)"),
                ("syntax_ok_rate", "syntax OK"),
                ("n_tests_mean", "tests per output"),
            ],
        ),
    ]
    for task, metrics in secondary:
        gen = gen_by_task.get(task)
        ref = ref_by_task.get(task)
        if not gen or not ref:
            continue
        gm = gen["metrics"]
        rm = ref["metrics"]
        for key, label in metrics:
            gv = gm.get(key)
            rv = rm.get(key)
            lines.append(
                "| `{}` | {} | {} | {} | {} |".format(
                    task, label, _fmt(rv), _fmt(gv), _fmt(_delta(gv, rv))
                )
            )
    lines.append("")
    lines.append("## Reading the result")
    lines.append("")
    lines.append(
        "- The generalist is not a routing candidate for the laptop: it is a 7B "
        "model, 1.25×–3.7× slower on five tasks and about 8.7× slower on "
        "`unit_test_generation` (it writes far more tests), and it does not win "
        "the deployment-relevant tasks overall."
    )
    lines.append(
        "- The SLM reference wins `code_generation`, `code_completion` and "
        "`unit_test_generation`, and wins `code_explanation` on ROUGE-L. The "
        "generalist wins `bug_detection` accuracy by 4.6 points, but both models "
        "are close to chance on that binary task."
    )
    lines.append(
        "- `code_explanation` heading compliance is saturated at 1.0 for both; "
        "ROUGE-L is the more informative stored signal."
    )
    lines.append(
        "- `code_completion` exact match is sparse; edit similarity is the "
        "secondary signal. The SLM also wins there."
    )
    lines.append(
        "- Refactoring pass@1 measures behaviour preservation, not refactoring "
        "quality; a no-op can pass."
    )
    lines.append(
        "- The result does not change the existing routing by itself. Any "
        "routing change needs a separate decision and a deployment check."
    )
    lines.append("")
    lines.append("## Refactoring format caveat")
    lines.append("")
    lines.append(
        "The generalist's `code_refactoring` score is `0.0` (0/60), but this is "
        "not a pure code-reasoning result. Manual inspection of the raw outputs "
        "for this run found that all 60 responses appended a `### Changes` "
        "section inside the code fence; only 8/60 closed the fence, and only "
        "8/60 parsed after removing the prose. The canonical prompt asks for "
        "code only, so this is a real output-contract failure, but it means the "
        "score is dominated by format non-compliance. It does not justify "
        "claiming the generalist cannot refactor; it does justify not deploying "
        "it behind a code-only interface without output parsing or a retry."
    )
    lines.append("")
    lines.append("## Limitations")
    lines.append("")
    lines.append("- One greedy sample per example; no sampling variance.")
    lines.append("- Kaggle T4 GPU numbers are not laptop CPU latency.")
    lines.append(
        "- The generalist and SLM use different tokenizers/chat templates, so "
        "token-level cost is not a controlled comparison."
    )
    lines.append(
        "- `bug_detection` accuracy is near chance for both models; treat the "
        "generalist's +4.6-point lead as weak evidence, not a robust win."
    )
    lines.append(
        "- The refactoring score is affected by output-format non-compliance; "
        "see the caveat above."
    )
    lines.append("- Raw outputs and private test data remain outside the repository.")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generalist-json", type=Path, required=True)
    parser.add_argument("--reference-json", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    args = parser.parse_args()

    generalist = json.loads(args.generalist_json.read_text(encoding="utf-8"))
    reference = json.loads(args.reference_json.read_text(encoding="utf-8"))
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(
            {
                "created_utc": generalist.get("created_utc"),
                "generalist": generalist,
                "reference": reference,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(build_markdown(generalist, reference), encoding="utf-8")
    print(f"Wrote {args.output_json}")
    print(f"Wrote {args.output_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
