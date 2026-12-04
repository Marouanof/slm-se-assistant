#!/usr/bin/env python3
"""Error-rate proxy for saved benchmark outputs.

This script reads the benchmark result JSONL files and aggregates the failure
signals already produced by the task evaluators. It does not run a model, does
not execute generated code and is **not** a hallucination detector.

The CDC asks for a "hallucination/error rate". No automatic hallucination
detector exists for these tasks, so this profile reports two separate,
reproducible proxies:

- **format error rate**: the output could not be used at all (empty output,
  compile/syntax failure, invalid JSON, missing required headings);
- **task failure rate**: the output was usable but did not satisfy the task
  metric (pass@1, valid unit-test suite, exact match, bug-detection accuracy).

These are not interchangeable across tasks and must not be summed into a single
"hallucination score". Only aggregates are written; raw generated code is not
stored in the output JSON.

Example:
    python analyze_error_rates.py \
        --run-dir path/to/qwen3_q4_run \
        --run-dir path/to/qwen15_q4_run \
        --labels qwen3_base_q4 qwen15_sft_v3_q4 \
        --output-json error_rates.json \
        --output-md error_rates.md
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
HARNESS_SCRIPTS = HERE.parents[2] / "harness" / "scripts"
if str(HARNESS_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(HARNESS_SCRIPTS))

from eval_saved_outputs import load_rows  # noqa: E402

TASKS = [
    "code_generation",
    "code_refactoring",
    "unit_test_generation",
    "bug_detection",
    "code_completion",
    "code_explanation",
]


def rate(count: int, total: int) -> float | None:
    return round(count / total, 4) if total else None


def mean_or_none(values: list[float]) -> float | None:
    return round(statistics.mean(values), 4) if values else None


def get_eval(row: dict[str, Any]) -> dict[str, Any]:
    value = row.get("eval")
    return value if isinstance(value, dict) else {}


def as_bool(value: Any) -> bool:
    return bool(value)


def analyze_rows(task: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    outputs = [str(row.get("output") or "") for row in rows]
    evals = [get_eval(row) for row in rows]
    empty = sum(1 for text in outputs if not text.strip())
    truncated = sum(1 for row in rows if as_bool(row.get("input_truncated")))

    result: dict[str, Any] = {
        "n": n,
        "empty_output": empty,
        "empty_output_rate": rate(empty, n),
        "input_truncated": truncated,
        "input_truncated_rate": rate(truncated, n),
        "eval_skipped": sum(1 for row in rows if as_bool(row.get("eval_skipped"))),
        "reasons": dict(
            Counter(
                str(item.get("reason"))
                for item in evals
                if item.get("reason") is not None
            ).most_common()
        ),
    }

    if task in ("code_generation", "code_refactoring"):
        compile_ok = sum(1 for item in evals if as_bool(item.get("compile_ok")))
        executed = sum(1 for item in evals if as_bool(item.get("executed")))
        timed_out = sum(1 for item in evals if as_bool(item.get("timed_out")))
        pass_values = [
            float(item.get("pass@1", 0.0)) for item in evals
        ]
        format_errors = n - compile_ok
        primary = mean_or_none(pass_values)
        result.update(
            {
                "primary_metric": "pass@1",
                "primary_value": primary,
                "task_failure_rate": round(1.0 - primary, 4)
                if primary is not None
                else None,
                "compile_ok": compile_ok,
                "compile_ok_rate": rate(compile_ok, n),
                "executed": executed,
                "executed_rate": rate(executed, n),
                "timed_out": timed_out,
                "format_error_count": format_errors,
                "format_error_rate": rate(format_errors, n),
            }
        )
        if task == "code_refactoring":
            changed = sum(1 for item in evals if as_bool(item.get("changed")))
            result["changed"] = changed
            result["changed_rate"] = rate(changed, n)
            result["noop_rate"] = rate(n - changed, n)
        return result

    if task == "unit_test_generation":
        syntax_ok = sum(1 for item in evals if as_bool(item.get("syntax_ok")))
        valid = sum(1 for item in evals if as_bool(item.get("valid_suite")))
        killed = sum(int(item.get("mutants_killed") or 0) for item in evals)
        mutants = sum(int(item.get("n_mutants") or 0) for item in evals)
        tests = [int(item.get("n_tests") or 0) for item in evals]
        format_errors = n - syntax_ok
        primary = rate(valid, n)
        result.update(
            {
                "primary_metric": "valid_suite",
                "primary_value": primary,
                "task_failure_rate": round(1.0 - primary, 4)
                if primary is not None
                else None,
                "syntax_ok": syntax_ok,
                "syntax_ok_rate": rate(syntax_ok, n),
                "valid_suite": valid,
                "valid_suite_rate": primary,
                "mutation_killed": killed,
                "mutation_mutants": mutants,
                "mutation_kill_rate": rate(killed, mutants),
                "test_functions_mean": mean_or_none(
                    [float(value) for value in tests]
                ),
                "format_error_count": format_errors,
                "format_error_rate": rate(format_errors, n),
            }
        )
        return result

    if task == "bug_detection":
        parse_ok = sum(1 for item in evals if as_bool(item.get("parse_ok")))
        tp = sum(int(item.get("tp") or 0) for item in evals)
        fp = sum(int(item.get("fp") or 0) for item in evals)
        fn = sum(int(item.get("fn") or 0) for item in evals)
        tn = sum(int(item.get("tn") or 0) for item in evals)
        predictions = [item.get("pred") for item in evals]
        pred_true = sum(1 for value in predictions if value is True)
        truth_true = sum(1 for item in evals if item.get("truth") is True)
        format_errors = n - parse_ok
        accuracy = rate(tp + tn, n)
        result.update(
            {
                "primary_metric": "accuracy",
                "primary_value": accuracy,
                "task_failure_rate": round(1.0 - accuracy, 4)
                if accuracy is not None
                else None,
                "parse_ok": parse_ok,
                "parse_ok_rate": rate(parse_ok, n),
                "classification_error_rate": rate(fp + fn, n),
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "tn": tn,
                "pred_true": pred_true,
                "pred_true_rate": rate(pred_true, n),
                "truth_true": truth_true,
                "truth_true_rate": rate(truth_true, n),
                "format_error_count": format_errors,
                "format_error_rate": rate(format_errors, n),
            }
        )
        return result

    if task == "code_completion":
        exact = sum(1 for item in evals if as_bool(item.get("exact_match")))
        empty_pred = sum(
            1 for item in evals if not str(item.get("pred") or "").strip()
        )
        similarities = [
            float(item.get("edit_similarity"))
            for item in evals
            if item.get("edit_similarity") is not None
        ]
        format_errors = empty_pred
        primary = rate(exact, n)
        result.update(
            {
                "primary_metric": "exact_match",
                "primary_value": primary,
                "task_failure_rate": round(1.0 - primary, 4)
                if primary is not None
                else None,
                "exact_match": exact,
                "exact_match_rate": primary,
                "edit_similarity_mean": mean_or_none(similarities),
                "empty_pred": empty_pred,
                "format_error_count": format_errors,
                "format_error_rate": rate(format_errors, n),
            }
        )
        return result

    if task == "code_explanation":
        headings_ok = sum(1 for item in evals if as_bool(item.get("headings_ok")))
        rouge = [
            float(item.get("rouge_l"))
            for item in evals
            if item.get("rouge_l") is not None
        ]
        format_errors = (n - headings_ok) + empty
        result.update(
            {
                "primary_metric": "headings_ok",
                "primary_value": rate(headings_ok, n),
                "task_failure_rate": None,
                "headings_ok": headings_ok,
                "headings_ok_rate": rate(headings_ok, n),
                "rouge_l_mean": mean_or_none(rouge),
                "format_error_count": format_errors,
                "format_error_rate": rate(format_errors, n),
            }
        )
        return result

    result.update(
        {
            "primary_metric": None,
            "primary_value": None,
            "task_failure_rate": None,
            "format_error_count": None,
            "format_error_rate": None,
        }
    )
    return result


def first_row_metadata(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {}
    first = rows[0]
    return {
        "run_id": first.get("run_id"),
        "model": first.get("model"),
        "profile": first.get("profile"),
        "quantization": first.get("quantization"),
        "model_sha256": first.get("model_sha256"),
    }


def build_summary(
    run_dirs: list[Path], labels: list[str], tasks: list[str]
) -> dict[str, Any]:
    summary: dict[str, Any] = {"tasks": {}, "totals": {}}
    total_n = 0
    total_format_errors = 0
    total_task_failures = 0
    total_task_failure_n = 0

    for task in tasks:
        summary["tasks"].setdefault(task, {})
        for label, run_dir in zip(labels, run_dirs):
            rows = load_rows(run_dir, task)
            if not rows:
                print(f"[{task}] {label}: no rows; skipped")
                continue
            item = {
                **first_row_metadata(rows),
                **analyze_rows(task, rows),
            }
            summary["tasks"][task][label] = item
            total_n += item["n"]
            if item.get("format_error_count") is not None:
                total_format_errors += item["format_error_count"]
            if item.get("task_failure_rate") is not None:
                total_task_failures += round(
                    item["n"] * item["task_failure_rate"]
                )
                total_task_failure_n += item["n"]
            print(
                f"[{task}] {label}: n={item['n']} "
                f"format_error_rate={item.get('format_error_rate')} "
                f"task_failure_rate={item.get('task_failure_rate')}"
            )

    summary["totals"] = {
        "n": total_n,
        "format_errors": total_format_errors,
        "format_error_rate": rate(total_format_errors, total_n),
        "task_failures": total_task_failures,
        "task_failure_n": total_task_failure_n,
        "task_failure_rate": rate(total_task_failures, total_task_failure_n),
        "note": (
            "Task failures are pooled over the tasks that have a binary primary "
            "metric; they are not a single hallucination score."
        ),
    }
    return summary


def pct(value: Any) -> str:
    if value is None:
        return "—"
    return f"{100.0 * float(value):.2f}%"


def build_markdown(summary: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# Error-rate proxy (Q4_K_M)")
    lines.append("")
    lines.append(
        "**Status:** descriptive profile of the saved Q4_K_M outputs. This is not "
        "a hallucination detector and not a new benchmark run."
    )
    lines.append("")
    lines.append("## Definition")
    lines.append("")
    lines.append(
        "- **Format error**: the output was unusable (empty output, compile or "
        "syntax failure, invalid JSON, missing required headings)."
    )
    lines.append(
        "- **Task failure**: the output was usable but did not satisfy the task "
        "metric (pass@1, valid unit-test suite, exact match, bug-detection "
        "accuracy)."
    )
    lines.append(
        "- These two rates are reported separately. They must not be summed into "
        "a single \"hallucination score\"."
    )
    lines.append("")
    lines.append("## Per-task summary")
    lines.append("")
    lines.append(
        "| Task | Label | n | Empty | Truncated | Format errors | Format error rate | Primary metric | Primary value | Task failure rate |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---|---:|---:|")
    for task, by_label in summary["tasks"].items():
        for label, item in by_label.items():
            lines.append(
                "| `{}` | `{}` | {} | {} | {} | {} | {} | `{}` | {} | {} |".format(
                    task,
                    label,
                    item["n"],
                    item["empty_output"],
                    item["input_truncated"],
                    item.get("format_error_count"),
                    pct(item.get("format_error_rate")),
                    item.get("primary_metric") or "—",
                    pct(item.get("primary_value")),
                    pct(item.get("task_failure_rate")),
                )
            )
    totals = summary["totals"]
    lines.append(
        "| **all** | — | {} | — | — | {} | {} | — | — | {} |".format(
            totals["n"],
            totals["format_errors"],
            pct(totals["format_error_rate"]),
            pct(totals["task_failure_rate"]),
        )
    )
    lines.append("")
    lines.append(
        "The pooled task-failure rate covers the {} examples with a binary "
        "primary metric; `code_explanation` is excluded because ROUGE-L has no "
        "binary failure threshold.".format(totals["task_failure_n"])
    )
    lines.append("")

    lines.append("## Execution reasons")
    lines.append("")
    lines.append("| Task | Label | Reasons |")
    lines.append("|---|---|---|")
    for task in ("code_generation", "code_refactoring", "unit_test_generation"):
        for label, item in summary["tasks"].get(task, {}).items():
            reasons = ", ".join(
                f"`{name}`={count}" for name, count in item["reasons"].items()
            )
            lines.append(f"| `{task}` | `{label}` | {reasons or '—'} |")
    lines.append("")

    lines.append("## Bug detection")
    lines.append("")
    lines.append(
        "| Label | n | Parse OK | Classification error | TP | FP | FN | TN | Pred true | Truth true |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for label, item in summary["tasks"].get("bug_detection", {}).items():
        lines.append(
            "| `{}` | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                label,
                item["n"],
                pct(item.get("parse_ok_rate")),
                pct(item.get("classification_error_rate")),
                item["tp"],
                item["fp"],
                item["fn"],
                item["tn"],
                pct(item.get("pred_true_rate")),
                pct(item.get("truth_true_rate")),
            )
        )
    lines.append("")

    lines.append("## Completion and explanation")
    lines.append("")
    lines.append(
        "| Task | Label | n | Exact match | Edit similarity | Headings OK | ROUGE-L |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for label, item in summary["tasks"].get("code_completion", {}).items():
        lines.append(
            "| `code_completion` | `{}` | {} | {} | {} | — | — |".format(
                label,
                item["n"],
                pct(item.get("exact_match_rate")),
                item.get("edit_similarity_mean"),
            )
        )
    for label, item in summary["tasks"].get("code_explanation", {}).items():
        lines.append(
            "| `code_explanation` | `{}` | {} | — | — | {} | {} |".format(
                label,
                item["n"],
                pct(item.get("headings_ok_rate")),
                item.get("rouge_l_mean"),
            )
        )
    lines.append("")

    lines.append("## Limitations")
    lines.append("")
    lines.append(
        "- This is a proxy built from existing evaluator signals, not a "
        "hallucination classifier."
    )
    lines.append(
        "- Task failure rates are task-specific and not comparable across tasks."
    )
    lines.append(
        "- The explanation task has no binary failure threshold; only heading "
        "compliance and ROUGE-L are reported."
    )
    lines.append(
        "- Only Q4_K_M outputs were available locally. FP16 and other models are "
        "not included in this table."
    )
    lines.append(
        "- Raw outputs are not committed; the aggregates are reproducible from "
        "the Kaggle result JSONL files."
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir",
        action="append",
        required=True,
        help="benchmark result directory (repeatable)",
    )
    parser.add_argument(
        "--labels",
        nargs="*",
        default=None,
        help="label per --run-dir",
    )
    parser.add_argument(
        "--tasks",
        nargs="*",
        default=TASKS,
        help="tasks to analyse",
    )
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args()

    run_dirs = [Path(path) for path in args.run_dir]
    labels = args.labels or [path.parent.name for path in run_dirs]
    if len(labels) != len(run_dirs):
        parser.error("--labels must have the same length as --run-dir")

    summary = build_summary(run_dirs, labels, args.tasks)
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {args.output_json}")

    if args.output_md:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(
            build_markdown(summary) + "\n", encoding="utf-8"
        )
        print(f"Wrote {args.output_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
