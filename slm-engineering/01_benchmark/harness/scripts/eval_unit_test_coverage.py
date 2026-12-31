"""Measure line and optional branch coverage of canonical solutions.

This script scores saved model outputs only: it does not run a model. For each
MBPP+ problem it combines the private canonical solution with the generated
tests, runs the tests under ``coverage.py``, and reports how much of the
canonical solution was executed.

The generated tests are first validated with the same isolated subprocess
sandbox used by the benchmark. Coverage is only measured for suites that pass on
the canonical solution, so an invalid suite is not credited with coverage.

Branch coverage is opt-in with ``--branch``; the default remains line coverage
so existing reports stay comparable.

Usage:
    python eval_unit_test_coverage.py \
        --run-dir results/baseline/qwen15_sft_v3/<run_id> \
        --run-dir results/quantization/qwen15_gguf/<run_id> \
        --labels fp16 q4_k_m \
        --private-dir datasets/private/test \
        --output-json unit_test_coverage.json

    python eval_unit_test_coverage.py \
        --run-dir results/quantization/qwen15_gguf/<run_id> \
        --labels q4_k_m --branch \
        --private-dir datasets/private/test \
        --output-json unit_test_branch_coverage.json
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from eval_saved_outputs import (  # noqa: E402
    extract_code_block,
    load_private,
    load_rows,
    strip_marker,
)
from sandbox_runner import (  # noqa: E402
    _PYTEST_STUB,
    _TEST_RUNNER,
    run_unit_tests,
)

def _solution_import_shim() -> str:
    """Import every public and private name from ``solution.py``."""
    return (
        "import solution as _solution\n"
        "globals().update({k: v for k, v in vars(_solution).items() "
        "if not k.startswith('__')})\n"
    )


def _write_program_files(tmp: Path, canonical: str, generated_tests: str) -> None:
    (tmp / "solution.py").write_text(canonical.rstrip() + "\n", encoding="utf-8")
    program = (
        _PYTEST_STUB
        + _solution_import_shim()
        + generated_tests.strip()
        + "\n"
        + _TEST_RUNNER
    )
    (tmp / "test_generated.py").write_text(program, encoding="utf-8")


def _run_coverage(tmp: Path, timeout: int, branch: bool = False) -> dict:
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    run_cmd = [
        sys.executable,
        "-m",
        "coverage",
        "run",
        *(["--branch"] if branch else []),
        "--source=solution",
        "--data-file=.coverage",
        "test_generated.py",
    ]
    json_cmd = [
        sys.executable,
        "-m",
        "coverage",
        "json",
        "-o",
        "coverage.json",
        "--data-file=.coverage",
    ]
    try:
        run = subprocess.run(
            run_cmd,
            cwd=tmp,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "coverage_timeout"}

    # Coverage data is still useful when the test process exits non-zero, but a
    # non-zero exit means the suite is not valid; the caller filters those out.
    try:
        report = subprocess.run(
            json_cmd,
            cwd=tmp,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "coverage_report_timeout"}

    report_path = tmp / "coverage.json"
    if not report_path.exists():
        tail = (report.stderr or run.stderr or "").strip().splitlines()
        return {
            "ok": False,
            "reason": "no_coverage_report",
            "returncode": run.returncode,
            "stderr_tail": tail[-1][:200] if tail else "",
        }
    data = json.loads(report_path.read_text(encoding="utf-8"))
    files = data.get("files") or {}
    solution = files.get("solution.py") or {}
    summary = solution.get("summary") or {}
    covered_lines = summary.get("covered_lines")
    num_statements = summary.get("num_statements")
    if not num_statements:
        return {"ok": False, "reason": "no_solution_coverage"}
    line_percent = 100.0 * float(covered_lines or 0) / float(num_statements)
    num_branches = summary.get("num_branches")
    covered_branches = summary.get("covered_branches")
    branch_percent = None
    if num_branches:
        branch_percent = 100.0 * float(covered_branches or 0) / float(num_branches)
    return {
        "ok": True,
        "tests_returncode": run.returncode,
        "percent": round(line_percent, 4),
        "covered_lines": covered_lines,
        "num_statements": num_statements,
        "missing_lines": solution.get("missing_lines", []),
        "branch_percent": round(branch_percent, 4) if branch_percent is not None else None,
        "covered_branches": covered_branches,
        "num_branches": num_branches,
        "missing_branches": solution.get("missing_branches", []),
    }


def measure_one(
    record: dict, generated_tests: str, timeout: int, branch: bool = False
) -> dict:
    artifacts = record.get("private_artifacts") or {}
    canonical = artifacts.get("canonical_solution")
    mutants = artifacts.get("mutants") or []
    if not canonical:
        return {"status": "missing_canonical_solution"}

    result = run_unit_tests(
        generated_tests,
        canonical,
        record["reference_tests"],
        mutants=mutants,
        timeout=timeout,
    )
    valid = bool(result.get("tests_pass_on_canonical"))
    base = {
        "valid_suite": valid,
        "mutation_kill_rate": result.get("mutation_kill_rate"),
        "n_mutants": result.get("n_mutants", 0),
        "mutants_killed": result.get("mutants_killed", 0),
        "valid_reason": result.get("reason"),
    }
    if not valid:
        return {**base, "status": "invalid_suite", "coverage_percent": 0.0}

    tmp = Path(tempfile.mkdtemp(prefix="slm-coverage-"))
    try:
        _write_program_files(tmp, canonical, generated_tests)
        coverage = _run_coverage(tmp, timeout, branch=branch)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if not coverage.get("ok"):
        return {**base, "status": "coverage_error", "coverage_percent": 0.0, **coverage}
    return {
        **base,
        "status": "ok",
        "coverage_percent": coverage["percent"],
        "covered_lines": coverage.get("covered_lines"),
        "num_statements": coverage.get("num_statements"),
        "missing_lines": coverage.get("missing_lines", []),
        "branch_coverage_percent": coverage.get("branch_percent"),
        "covered_branches": coverage.get("covered_branches"),
        "num_branches": coverage.get("num_branches"),
        "missing_branches": coverage.get("missing_branches", []),
    }


def score_run(
    run_dir: Path, private: dict[str, dict], timeout: int, branch: bool = False
) -> tuple[dict, list[dict]]:
    rows = load_rows(run_dir, "unit_test_generation")
    details: list[dict] = []
    valid = 0
    measured = 0
    full = 0
    coverage_values: list[float] = []
    branch_values: list[float] = []
    branch_measured = 0
    branch_full = 0
    branches_total = 0
    branches_covered = 0
    total_mutants = 0
    killed = 0

    for row in rows:
        pid = row["id"]
        if pid not in private:
            continue
        record = private[pid]
        tests = extract_code_block(strip_marker(row["output"]))
        result = measure_one(record, tests, timeout, branch=branch)
        if result.get("valid_suite"):
            valid += 1
            total_mutants += int(result.get("n_mutants") or 0)
            killed += int(result.get("mutants_killed") or 0)
        if result.get("status") == "ok":
            measured += 1
            value = float(result["coverage_percent"])
            coverage_values.append(value)
            if value >= 99.999:
                full += 1
            branch_value = result.get("branch_coverage_percent")
            if branch_value is not None:
                branch_measured += 1
                branch_values.append(float(branch_value))
                branches_total += int(result.get("num_branches") or 0)
                branches_covered += int(result.get("covered_branches") or 0)
                if float(branch_value) >= 99.999:
                    branch_full += 1
        details.append({"id": pid, **result})

    n = len(details)
    coverage_mean_valid = (
        round(statistics.mean(coverage_values), 4) if coverage_values else None
    )
    coverage_median_valid = (
        round(statistics.median(coverage_values), 4) if coverage_values else None
    )
    coverage_mean_all = (
        round(sum(coverage_values) / n, 4) if n else None
    )
    summary = {
        "n": n,
        "valid_suites": valid,
        "valid_suite_rate": round(valid / n, 4) if n else None,
        "coverage_measured": measured,
        "coverage_mean_valid": coverage_mean_valid,
        "coverage_median_valid": coverage_median_valid,
        "coverage_mean_all": coverage_mean_all,
        "full_coverage_suites": full,
        "mutants_total_valid": total_mutants,
        "mutants_killed_valid": killed,
        "mutation_kill_rate_aggregate": (
            round(killed / total_mutants, 4) if total_mutants else None
        ),
    }
    if branch:
        summary.update(
            {
                "branch_coverage_measured": branch_measured,
                "branch_coverage_mean_valid": (
                    round(statistics.mean(branch_values), 4)
                    if branch_values
                    else None
                ),
                "branch_coverage_median_valid": (
                    round(statistics.median(branch_values), 4)
                    if branch_values
                    else None
                ),
                "branch_coverage_mean_all": (
                    round(sum(branch_values) / n, 4) if n else None
                ),
                "branch_full_suites": branch_full,
                "branches_total_valid": branches_total,
                "branches_covered_valid": branches_covered,
                "branch_coverage_aggregate": (
                    round(100.0 * branches_covered / branches_total, 4)
                    if branches_total
                    else None
                ),
            }
        )
    return summary, details


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", action="append", required=True)
    parser.add_argument("--labels", nargs="*", default=None)
    parser.add_argument("--private-dir", required=True)
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument(
        "--branch",
        action="store_true",
        help="also collect branch coverage (coverage.py --branch)",
    )
    parser.add_argument("--output-json", default=None)
    parser.add_argument("--details-json", default=None)
    args = parser.parse_args()

    run_dirs = [Path(p) for p in args.run_dir]
    labels = args.labels or [path.parent.name for path in run_dirs]
    if len(labels) != len(run_dirs):
        parser.error("--labels must have the same length as --run-dir")

    private = load_private(Path(args.private_dir), "unit_test_generation")
    summary: dict[str, dict] = {}
    details: dict[str, list[dict]] = {}
    for label, run_dir in zip(labels, run_dirs):
        print(f"[unit_test_coverage] {label} ({run_dir}) ...", flush=True)
        summary[label], details[label] = score_run(
            run_dir, private, args.timeout, branch=args.branch
        )
        print(json.dumps(summary[label]), flush=True)

    if args.output_json:
        Path(args.output_json).write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
        print("wrote", args.output_json)
    if args.details_json:
        Path(args.details_json).write_text(
            json.dumps(details, indent=2) + "\n", encoding="utf-8"
        )
        print("wrote", args.details_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
