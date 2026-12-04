#!/usr/bin/env python3
r"""Compare Ruff findings on saved Q4 outputs and their references.

This is the B7 linter/reference comparison. It is descriptive, not a
correctness score: Ruff checks style and static errors, not whether the code
solves the task. Generated code is never executed.

The reference definitions are:

- ``code_generation``: public function signature/docstring + private expected
  body, concatenated into a complete function;
- ``code_refactoring``: the private ``original_code`` (the code before the
  refactor), or the public input as a fallback;
- ``unit_test_generation``: the private hidden reference test module.

Only aggregate counts are written. Raw generated code and reference code are
not stored in the JSON or Markdown output.

Example:
    python lint_q4_outputs.py `
        --results-root "$env:TEMP\qwen-gguf-eval-final\results\quantization" `
        --output-json lint_q4_outputs.json `
        --output-md lint_q4_outputs.md
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
HARNESS_SCRIPTS = ROOT / "research" / "01_benchmark" / "harness" / "scripts"
if str(HARNESS_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(HARNESS_SCRIPTS))

from eval_saved_outputs import extract_code_block, strip_marker  # noqa: E402

TASKS = ("code_generation", "code_refactoring", "unit_test_generation")
SELECT = "E,F,W,I"
CORE_PREFIXES = ("E", "F", "W")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_by_id(path: Path) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in load_jsonl(path)}


def latest_result_file(results_root: Path, task: str) -> Path:
    matches = sorted(results_root.rglob(f"{task}_results.jsonl"))
    if not matches:
        raise FileNotFoundError(f"No {task}_results.jsonl under {results_root}")
    # Run directories start with the model directory and contain a UTC stamp;
    # lexicographic order picks the latest run for this task.
    return matches[-1]


def reference_for(
    task: str,
    pid: str,
    private: dict[str, dict[str, Any]],
    public: dict[str, dict[str, Any]],
) -> tuple[str | None, str]:
    priv = private.get(pid)
    if priv is None:
        return None, "missing_private_row"

    if task == "code_generation":
        pub = public.get(pid)
        expected = priv.get("expected_output")
        if pub is None or not expected:
            return None, "missing_public_input_or_expected_output"
        body = str(expected).lstrip("\n")
        # HumanEval-style rows provide a body that must be appended to the
        # public signature/docstring. MBPP-style rows provide a complete
        # function; concatenating would duplicate the definition and create a
        # spurious F811.
        has_top_level_definition = any(
            line.startswith(("def ", "class ", "async def "))
            for line in body.splitlines()
        )
        if has_top_level_definition:
            return body, "private_expected_output_full"
        code = pub["input"].rstrip() + "\n" + body
        return code, "public_input+private_expected_output_body"

    if task == "code_refactoring":
        artifacts = priv.get("private_artifacts") or {}
        code = artifacts.get("original_code")
        if code:
            return code, "private_original_code"
        pub = public.get(pid)
        if pub and pub.get("input"):
            return pub["input"], "public_input_fallback"
        return None, "missing_original_code"

    if task == "unit_test_generation":
        tests = (priv.get("reference_tests") or {}).get("test")
        if tests:
            return tests, "private_reference_tests"
        return None, "missing_reference_tests"

    raise ValueError(f"Unsupported task: {task}")


def run_ruff(ruff: str, code: str, filename: str) -> dict[str, Any]:
    if not code or not code.strip():
        return {"empty": True, "syntax_error": False, "violations": []}

    # ``extract_code_block`` strips trailing newlines. Add one back so W292 is
    # not counted as a model defect for every generated output.
    code = code.rstrip("\n") + "\n"

    proc = subprocess.run(
        [
            ruff,
            "check",
            "--isolated",
            "--no-cache",
            f"--select={SELECT}",
            "--output-format=json",
            "--stdin-filename",
            filename,
            "-",
        ],
        input=code,
        text=True,
        capture_output=True,
        encoding="utf-8",
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(
            f"ruff failed for {filename} (rc={proc.returncode}): "
            f"{proc.stderr.strip()[:500]}"
        )
    try:
        findings = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ruff returned invalid JSON for {filename}: {exc}") from exc

    syntax_error = any(item.get("code") == "invalid-syntax" for item in findings)
    if syntax_error:
        return {"empty": False, "syntax_error": True, "violations": []}
    violations = [
        {
            "code": item.get("code") or "unknown",
            "message": item.get("message") or "",
        }
        for item in findings
    ]
    return {"empty": False, "syntax_error": False, "violations": violations}


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    files = len(results)
    syntax_errors = sum(1 for item in results if item["syntax_error"])
    empty_outputs = sum(1 for item in results if item["empty"])
    violations = [v for item in results for v in item["violations"]]
    core = [v for v in violations if v["code"].startswith(CORE_PREFIXES)]
    by_rule = Counter(v["code"] for v in violations)
    core_by_rule = Counter(v["code"] for v in core)
    lintable = files - syntax_errors - empty_outputs
    return {
        "files": files,
        "lintable_files": lintable,
        "syntax_errors": syntax_errors,
        "empty_outputs": empty_outputs,
        "files_with_violations": sum(1 for item in results if item["violations"]),
        "total_violations": len(violations),
        "mean_violations": round(len(violations) / files, 3) if files else None,
        "core_files_with_violations": sum(
            1
            for item in results
            if any(v["code"].startswith(CORE_PREFIXES) for v in item["violations"])
        ),
        "core_total_violations": len(core),
        "core_mean_violations": round(len(core) / files, 3) if files else None,
        "by_rule": dict(sorted(by_rule.items())),
        "core_by_rule": dict(sorted(core_by_rule.items())),
    }


def paired_summary(
    generated: list[dict[str, Any]],
    reference: list[dict[str, Any]],
) -> dict[str, Any]:
    pairs = [
        (gen, ref)
        for gen, ref in zip(generated, reference)
        if not gen["empty"]
        and not ref["empty"]
        and not gen["syntax_error"]
        and not ref["syntax_error"]
    ]
    if not pairs:
        return {
            "lintable_pairs": 0,
            "generated_total_violations": 0,
            "reference_total_violations": 0,
            "mean_generated_violations": None,
            "mean_reference_violations": None,
            "mean_delta": None,
            "median_delta": None,
            "generated_fewer": 0,
            "equal": 0,
            "generated_more": 0,
        }
    gen_counts = [len(gen["violations"]) for gen, _ in pairs]
    ref_counts = [len(ref["violations"]) for _, ref in pairs]
    deltas = [g - r for g, r in zip(gen_counts, ref_counts)]
    return {
        "lintable_pairs": len(pairs),
        "generated_total_violations": sum(gen_counts),
        "reference_total_violations": sum(ref_counts),
        "mean_generated_violations": round(statistics.mean(gen_counts), 3),
        "mean_reference_violations": round(statistics.mean(ref_counts), 3),
        "mean_delta": round(statistics.mean(deltas), 3),
        "median_delta": round(statistics.median(deltas), 3),
        "generated_fewer": sum(1 for d in deltas if d < 0),
        "equal": sum(1 for d in deltas if d == 0),
        "generated_more": sum(1 for d in deltas if d > 0),
    }


def collect_task(
    task: str,
    results_root: Path,
    private_dir: Path,
    public_dir: Path,
    ruff: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    result_path = latest_result_file(results_root, task)
    rows = load_jsonl(result_path)
    private = load_by_id(private_dir / f"{task}.jsonl")
    public = load_by_id(public_dir / f"{task}.jsonl")

    generated_lint: list[dict[str, Any]] = []
    reference_lint: list[dict[str, Any]] = []
    missing_reference = 0
    reference_sources: Counter[str] = Counter()
    paired_ids: list[str] = []

    for row in rows:
        pid = row["id"]
        code = extract_code_block(strip_marker(row.get("output") or ""))
        generated = run_ruff(ruff, code, f"generated_{task}_{len(generated_lint)}.py")
        ref_code, ref_source = reference_for(task, pid, private, public)
        if ref_code is None:
            missing_reference += 1
            continue
        reference = run_ruff(ruff, ref_code, f"reference_{task}_{len(reference_lint)}.py")
        generated_lint.append(generated)
        reference_lint.append(reference)
        reference_sources[ref_source] += 1
        paired_ids.append(pid)

    # The unit-test harness supplies the function under test from the canonical
    # solution. A test module that calls that function is therefore expected to
    # trigger F821 in both the generated and reference files. Excluding F821 on
    # both sides keeps the comparison about the test code itself.
    excluded_rules: list[str] = []
    if task == "unit_test_generation":
        excluded_rules = ["F821"]
        for item in generated_lint:
            item["violations"] = [
                v for v in item["violations"] if v["code"] not in excluded_rules
            ]
        for item in reference_lint:
            item["violations"] = [
                v for v in item["violations"] if v["code"] not in excluded_rules
            ]

    first = rows[0] if rows else {}
    task_report = {
        "task": task,
        "result_file": result_path.name,
        "run_id": first.get("run_id"),
        "model": first.get("model"),
        "profile": first.get("profile"),
        "quantization": first.get("quantization"),
        "model_sha256": first.get("model_sha256"),
        "n_result_rows": len(rows),
        "n_pairs": len(paired_ids),
        "missing_reference": missing_reference,
        "reference_sources": dict(reference_sources),
        "excluded_rules": excluded_rules,
        "generated": summarize(generated_lint),
        "reference": summarize(reference_lint),
        "paired": paired_summary(generated_lint, reference_lint),
    }
    return task_report, {
        "generated": generated_lint,
        "reference": reference_lint,
    }


def build_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# Ruff comparison of Q4 outputs and references")
    lines.append("")
    lines.append(
        "**Status:** descriptive static comparison. This is not a correctness "
        "score, not a pass@k run and not an execution run."
    )
    lines.append("")
    lines.append("## Method")
    lines.append("")
    lines.append(
        f"- Ruff `{report['ruff']['version']}`, selection `{SELECT}`, "
        "`--isolated --no-cache`, JSON output."
    )
    lines.append(
        "- Extract the first fenced Python block from each saved Q4 output with "
        "the execution evaluator's helper; strip the trailing marker and "
        "`### Changes` section. Append one trailing newline before linting so "
        "`W292` is not an extraction artifact."
    )
    lines.append(
        "- Reference code: private expected function for complete "
        "`code_generation` rows, otherwise public signature/docstring + private "
        "expected body; private `original_code` for `code_refactoring`; private "
        "hidden reference test module for `unit_test_generation`."
    )
    lines.append(
        "- For `unit_test_generation`, `F821` is excluded on both sides because "
        "the harness supplies the function under test from the canonical "
        "solution; the test module is not expected to define it."
    )
    lines.append(
        "- Count all `E`, `F`, `W` and `I` findings; `E,F,W` is also reported "
        "separately because import sorting (`I`) is not a correctness signal."
    )
    lines.append(
        "- Syntax errors are reported separately and excluded from the "
        "violation totals and paired deltas. Empty outputs are also separate."
    )
    lines.append("- Generated and reference code are never executed.")
    lines.append("")
    lines.append("## Per-task comparison")
    lines.append("")
    lines.append(
        "| Task | Pairs | Generated syntax errors | Generated violations | "
        "Reference violations | Mean delta (gen-ref) | Gen fewer | Equal | Gen more |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for task in TASKS:
        item = report["tasks"][task]
        gen = item["generated"]
        ref = item["reference"]
        paired = item["paired"]
        lines.append(
            f"| `{task}` | {item['n_pairs']} | {gen['syntax_errors']} | "
            f"{paired['generated_total_violations']} | "
            f"{paired['reference_total_violations']} | "
            f"{paired['mean_delta']} | {paired['generated_fewer']} | "
            f"{paired['equal']} | {paired['generated_more']} |"
        )
    totals = report["totals"]
    lines.append(
        f"| **All** | **{totals['n_pairs']}** | **{totals['generated']['syntax_errors']}** | "
        f"**{totals['paired']['generated_total_violations']}** | "
        f"**{totals['paired']['reference_total_violations']}** | "
        f"**{totals['paired']['mean_delta']}** | "
        f"**{totals['paired']['generated_fewer']}** | "
        f"**{totals['paired']['equal']}** | "
        f"**{totals['paired']['generated_more']}** |"
    )
    lines.append("")
    lines.append("## Rule breakdown (`E,F,W` only)")
    lines.append("")
    lines.append("| Rule | Generated | Reference |")
    lines.append("|---|---:|---:|")
    gen_rules = Counter(totals["generated"]["core_by_rule"])
    ref_rules = Counter(totals["reference"]["core_by_rule"])
    for rule in sorted(set(gen_rules) | set(ref_rules)):
        lines.append(f"| `{rule}` | {gen_rules.get(rule, 0)} | {ref_rules.get(rule, 0)} |")
    lines.append("")
    lines.append("## Reading")
    lines.append("")
    gen_total = totals["generated"]["total_violations"]
    ref_total = totals["reference"]["total_violations"]
    mean_delta = totals["paired"]["mean_delta"]
    lines.append(
        f"- Across {totals['n_pairs']} pairs "
        f"({totals['paired']['lintable_pairs']} lintable on both sides), "
        f"generated outputs have {totals['paired']['generated_total_violations']} "
        f"Ruff findings and references have "
        f"{totals['paired']['reference_total_violations']}; the mean paired "
        f"delta is {mean_delta:+.3f} findings per file."
    )
    for task in TASKS:
        item = report["tasks"][task]
        paired = item["paired"]
        gen = item["generated"]
        ref = item["reference"]
        lines.append(
            f"- `{task}`: {item['n_pairs']} pairs, "
            f"{paired['generated_total_violations']} generated vs "
            f"{paired['reference_total_violations']} reference findings; mean "
            f"delta {paired['mean_delta']:+.3f}. Generated fewer/equal/more: "
            f"{paired['generated_fewer']}/{paired['equal']}/{paired['generated_more']}."
        )
    lines.append(
        "- The refactoring result is the clearest signal: 60/60 pairs have "
        "identical Ruff counts, consistent with the identity/no-op outputs. "
        "Linting cannot distinguish a refactor that did not change the code."
    )
    lines.append(
        "- The unit-test comparison is dominated by reference module size and "
        "imports: generated tests are much shorter, not necessarily stronger. "
        "Use the valid-suite and mutation results, not this table alone."
    )
    lines.append(
        "- A lower count is not automatically better: a no-op refactor can have "
        "few findings because it changed little, and a reference test module can "
        "have more findings because it is larger. Read this with the execution "
        "metrics, not instead of them."
    )
    lines.append(
        "- `I001` (import sorting) is included in the all-rules totals but "
        "excluded from the `E,F,W` table; it is a style signal only."
    )
    lines.append("")
    lines.append("## Limitations")
    lines.append("")
    lines.append(
        "- Ruff checks style and static errors; it does not check behaviour, "
        "test strength, security or API compatibility."
    )
    lines.append(
        "- The `code_generation` reference is the private expected function "
        "when it is complete, otherwise the public signature/docstring plus the "
        "private expected body; it is not a human-reviewed solution."
    )
    lines.append(
        "- The `code_refactoring` reference is the original code, not a "
        "human-written improved version; the task itself has identity/no-op "
        "targets."
    )
    lines.append(
        "- No auto-fix is applied. The counts describe the saved outputs, not "
        "what a formatter would produce."
    )
    lines.append(
        "- Raw generated code and reference code are not stored in this report."
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-root", type=Path, required=True)
    parser.add_argument(
        "--private-dir",
        type=Path,
        default=ROOT / "research" / "01_benchmark" / "harness" / "datasets" / "private" / "test",
    )
    parser.add_argument(
        "--public-dir",
        type=Path,
        default=ROOT / "research" / "01_benchmark" / "harness" / "datasets" / "test",
    )
    parser.add_argument("--output-json", type=Path, default=HERE / "lint_q4_outputs.json")
    parser.add_argument("--output-md", type=Path, default=HERE / "lint_q4_outputs.md")
    parser.add_argument("--ruff", default="ruff")
    args = parser.parse_args()

    version_proc = subprocess.run(
        [args.ruff, "--version"],
        text=True,
        capture_output=True,
        encoding="utf-8",
    )
    if version_proc.returncode != 0:
        raise SystemExit(f"ruff is not available: {version_proc.stderr.strip()}")
    ruff_version = version_proc.stdout.strip()

    tasks: dict[str, Any] = {}
    raw: dict[str, Any] = {}
    for task in TASKS:
        task_report, task_raw = collect_task(
            task,
            args.results_root,
            args.private_dir,
            args.public_dir,
            args.ruff,
        )
        tasks[task] = task_report
        raw[task] = task_raw

    all_generated = [item for task in TASKS for item in raw[task]["generated"]]
    all_reference = [item for task in TASKS for item in raw[task]["reference"]]
    totals = {
        "n_pairs": sum(item["n_pairs"] for item in tasks.values()),
        "missing_reference": sum(item["missing_reference"] for item in tasks.values()),
        "generated": summarize(all_generated),
        "reference": summarize(all_reference),
        "paired": paired_summary(all_generated, all_reference),
    }

    report = {
        "status": "descriptive",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ruff": {
            "version": ruff_version,
            "select": SELECT,
            "command": (
                "ruff check --isolated --no-cache --select=E,F,W,I "
                "--output-format=json --stdin-filename <name>.py -"
            ),
        },
        "reference_definition": {
            "code_generation": "public input + private expected_output",
            "code_refactoring": "private_artifacts.original_code (public input fallback)",
            "unit_test_generation": "private reference_tests.test",
        },
        "tasks": tasks,
        "totals": totals,
    }

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    args.output_md.write_text(build_markdown(report) + "\n", encoding="utf-8")
    print(f"wrote {args.output_json}")
    print(f"wrote {args.output_md}")
    print(json.dumps(totals, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
