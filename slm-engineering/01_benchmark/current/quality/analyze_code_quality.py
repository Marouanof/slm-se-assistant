#!/usr/bin/env python3
"""Static code-quality profile for saved generated outputs.

This script reads the benchmark result JSONL files, extracts the generated code
and computes simple, reproducible structural metrics. It does not run a model,
does not execute generated code and does not claim correctness.

Metrics are deliberately standard-library only:

- syntax validity;
- non-blank lines;
- function count and function length;
- approximate cyclomatic complexity from AST decision nodes;
- docstring coverage;
- for unit-test outputs, test-function and assertion counts.

Raw generated code is not written to the output JSON; only aggregates are kept.

Example:
    python analyze_code_quality.py \
        --run-dir path/to/qwen3_q4_run \
        --run-dir path/to/qwen15_q4_run \
        --labels qwen3_base_q4 qwen15_sft_v3_q4 \
        --tasks code_generation code_refactoring unit_test_generation \
        --output-json code_quality.json
"""

from __future__ import annotations

import argparse
import ast
import json
import statistics
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
HARNESS_SCRIPTS = HERE.parents[2] / "harness" / "scripts"
if str(HARNESS_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(HARNESS_SCRIPTS))

from eval_saved_outputs import (  # noqa: E402
    extract_code_block,
    load_rows,
    strip_marker,
)

CONTROL_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.IfExp,
    ast.Try,
    ast.Match,
)


def function_complexity(node: ast.AST) -> int:
    """Approximate cyclomatic complexity with AST decision nodes."""
    score = 1
    for child in ast.walk(node):
        if isinstance(child, CONTROL_NODES):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            score += 1 + len(child.ifs)
    return score


def analyze_text(text: str) -> dict[str, Any]:
    code = extract_code_block(strip_marker(text))
    nonblank_lines = sum(1 for line in code.splitlines() if line.strip())
    result: dict[str, Any] = {
        "syntax_ok": False,
        "nonblank_lines": nonblank_lines,
        "functions": 0,
        "classes": 0,
        "function_length_mean": None,
        "function_length_max": None,
        "complexity_mean": None,
        "complexity_max": None,
        "docstring_rate": None,
        "test_functions": 0,
        "asserts": 0,
        "pytest_raises_calls": 0,
        "imports_pytest": False,
    }
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as exc:
        result["syntax_error"] = type(exc).__name__
        return result

    result["syntax_ok"] = True
    functions = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    result["functions"] = len(functions)
    result["classes"] = len(classes)

    if functions:
        lengths = [
            (getattr(node, "end_lineno", node.lineno) or node.lineno)
            - node.lineno
            + 1
            for node in functions
        ]
        complexities = [function_complexity(node) for node in functions]
        docstrings = [
            bool(ast.get_docstring(node)) for node in functions
        ]
        result["function_length_mean"] = round(statistics.mean(lengths), 2)
        result["function_length_max"] = max(lengths)
        result["complexity_mean"] = round(statistics.mean(complexities), 2)
        result["complexity_max"] = max(complexities)
        result["docstring_rate"] = round(
            sum(docstrings) / len(docstrings), 4
        )

    tests = [node for node in functions if node.name.startswith("test_")]
    result["test_functions"] = len(tests)
    result["asserts"] = sum(
        isinstance(node, ast.Assert) for node in ast.walk(tree)
    )
    result["pytest_raises_calls"] = sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "raises"
    )
    result["imports_pytest"] = any(
        isinstance(node, ast.Import)
        and any(alias.name == "pytest" for alias in node.names)
        for node in ast.walk(tree)
    ) or any(
        isinstance(node, ast.ImportFrom)
        and node.module == "pytest"
        for node in ast.walk(tree)
    )
    return result


def mean_or_none(values: list[float]) -> float | None:
    return round(statistics.mean(values), 4) if values else None


def median_or_none(values: list[float]) -> float | None:
    return round(statistics.median(values), 4) if values else None


def summarize(details: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(details)
    syntax_ok = sum(1 for item in details if item["syntax_ok"])
    functions = [item["functions"] for item in details]
    lengths = [
        item["function_length_mean"]
        for item in details
        if item["function_length_mean"] is not None
    ]
    complexities = [
        item["complexity_mean"]
        for item in details
        if item["complexity_mean"] is not None
    ]
    docstrings = [
        item["docstring_rate"]
        for item in details
        if item["docstring_rate"] is not None
    ]
    return {
        "n": n,
        "syntax_ok": syntax_ok,
        "syntax_ok_rate": round(syntax_ok / n, 4) if n else None,
        "nonblank_lines_mean": mean_or_none(
            [float(item["nonblank_lines"]) for item in details]
        ),
        "nonblank_lines_median": median_or_none(
            [float(item["nonblank_lines"]) for item in details]
        ),
        "functions_mean": mean_or_none([float(value) for value in functions]),
        "function_length_mean": mean_or_none(lengths),
        "function_length_max": max(lengths) if lengths else None,
        "complexity_mean": mean_or_none(complexities),
        "complexity_max": max(complexities) if complexities else None,
        "docstring_rate_mean": mean_or_none(docstrings),
        "test_functions_mean": mean_or_none(
            [float(item["test_functions"]) for item in details]
        ),
        "asserts_mean": mean_or_none(
            [float(item["asserts"]) for item in details]
        ),
        "pytest_raises_calls_mean": mean_or_none(
            [float(item["pytest_raises_calls"]) for item in details]
        ),
        "imports_pytest_rate": round(
            sum(1 for item in details if item["imports_pytest"]) / n, 4
        )
        if n
        else None,
    }


def first_row_metadata(run_dir: Path, task: str) -> dict[str, Any]:
    rows = load_rows(run_dir, task)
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
        default=["code_generation", "code_refactoring", "unit_test_generation"],
    )
    parser.add_argument("--output-json", type=Path, required=True)
    args = parser.parse_args()

    run_dirs = [Path(path) for path in args.run_dir]
    labels = args.labels or [path.parent.name for path in run_dirs]
    if len(labels) != len(run_dirs):
        parser.error("--labels must have the same length as --run-dir")

    summary: dict[str, dict[str, Any]] = {}
    for task in args.tasks:
        for label, run_dir in zip(labels, run_dirs):
            rows = load_rows(run_dir, task)
            if not rows:
                print(f"[{task}] {label}: no rows; skipped")
                continue
            details = [analyze_text(row.get("output", "")) for row in rows]
            summary.setdefault(task, {})
            summary[task][label] = {
                **first_row_metadata(run_dir, task),
                **summarize(details),
            }
            print(
                f"[{task}] {label}: n={summary[task][label]['n']} "
                f"syntax_ok={summary[task][label]['syntax_ok_rate']} "
                f"complexity_mean={summary[task][label]['complexity_mean']}"
            )

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {args.output_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
