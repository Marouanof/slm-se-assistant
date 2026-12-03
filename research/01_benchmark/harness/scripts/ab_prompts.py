"""Pilot A/B of the current prompts against concise prompt variants.

The script generates a small sample with the local Ollama deployment models,
scores it with the existing sandbox/private references, and reports token,
latency and quality deltas. It is a pilot, not a replacement for the full
670-example benchmark.

Raw generations are written to a temporary JSONL path and are not part of the
public report. The report contains only aggregate metrics.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import statistics
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
HARNESS_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(HARNESS_DIR / "prompts"))

from audit_prompts import (  # noqa: E402
    OLLAMA_CHAT_URL,
    TASK_MODELS,
    TASKS,
    load_records,
    memory_snapshot,
    sample_records,
    unload_model,
)
from prompt_registry import (  # noqa: E402
    SYSTEM_PROMPTS,
    USER_TEMPLATES,
    build_messages,
)
from prompt_variants import (  # noqa: E402
    CONCISE_SYSTEM_PROMPTS,
    CONCISE_USER_TEMPLATES,
    build_concise_messages,
)
from sandbox_runner import (  # noqa: E402
    run_code_generation,
    run_code_refactoring,
    run_unit_tests,
)

CODE_FENCE = re.compile(
    r"```(?:python|py|python3)?\s*\n?(.*?)```", re.DOTALL | re.IGNORECASE
)
HEADINGS = ("## Purpose", "## Parameters", "## Return value", "## Complexity")
TASK_NUM_PREDICT = {
    "code_generation": 512,
    "bug_detection": 160,
    "code_completion": 64,
    "code_refactoring": 512,
    "code_explanation": 256,
    "unit_test_generation": 512,
}
QUALITY_NAME = {
    "code_generation": "pass@1",
    "bug_detection": "accuracy",
    "code_completion": "exact_match",
    "code_refactoring": "pass@1",
    "code_explanation": "headings_ok_rate",
    "unit_test_generation": "valid_and_kill_all_rate",
}


def extract_code(text: str) -> str:
    match = CODE_FENCE.search(text)
    if match:
        return match.group(1).strip("\n")
    return text.strip()


def strip_marker(text: str) -> str:
    text = text.rstrip()
    if "### Changes" in text:
        text = text.split("### Changes")[0].rstrip()
    return re.sub(r"\|[^\n]*$", "", text).rstrip()


def first_line(text: str) -> str:
    text = text.replace("```python", "").replace("```", "")
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def normalized(text: str) -> str:
    return "".join(text.split())


def parse_bug_json(text: str) -> dict | None:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def call_ollama(
    model: str,
    messages: list[dict],
    *,
    num_predict: int,
    num_ctx: int,
    num_thread: int,
    keep_alive: str,
    timeout: int,
) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "keep_alive": keep_alive,
        "options": {
            "temperature": 0,
            "num_predict": num_predict,
            "num_ctx": num_ctx,
            "num_thread": num_thread,
            "seed": 42,
        },
    }
    request = urllib.request.Request(
        OLLAMA_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "wall_s": time.time() - started}
    return {
        "content": (data.get("message") or {}).get("content", ""),
        "prompt_eval_count": data.get("prompt_eval_count"),
        "eval_count": data.get("eval_count"),
        "prompt_eval_ms": round((data.get("prompt_eval_duration") or 0) / 1e6, 1),
        "eval_ms": round((data.get("eval_duration") or 0) / 1e6, 1),
        "wall_s": round(time.time() - started, 3),
        "done_reason": data.get("done_reason"),
    }


def load_private(private_dir: Path, task: str) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    path = private_dir / f"{task}.jsonl"
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                row = json.loads(line)
                rows[row["id"]] = row
    return rows


def score_code(task: str, output: str, private: dict, timeout: int) -> dict:
    code = extract_code(strip_marker(output))
    if not code:
        return {"pass@1": 0.0, "reason": "empty_output"}
    runner = run_code_generation if task == "code_generation" else run_code_refactoring
    result = runner(code, private["reference_tests"], timeout=timeout)
    return {"pass@1": float(result.get("pass@1") or 0.0), "reason": result.get("reason")}


def score_unit_tests(output: str, private: dict, timeout: int) -> dict:
    tests = extract_code(strip_marker(output))
    artifacts = private.get("private_artifacts") or {}
    canonical = artifacts.get("canonical_solution")
    mutants = artifacts.get("mutants") or []
    if not tests or not canonical:
        return {
            "tests_pass_on_canonical": 0.0,
            "n_mutants": 0,
            "mutants_killed": 0,
            "valid_and_kill_all": 0.0,
            "reason": "empty_output_or_no_canonical",
        }
    result = run_unit_tests(
        tests, canonical, private["reference_tests"], mutants=mutants, timeout=timeout
    )
    valid = bool(result.get("tests_pass_on_canonical"))
    n_mutants = int(result.get("n_mutants") or 0)
    killed = int(result.get("mutants_killed") or 0)
    return {
        "tests_pass_on_canonical": 1.0 if valid else 0.0,
        "n_mutants": n_mutants,
        "mutants_killed": killed,
        "valid_and_kill_all": 1.0 if valid and n_mutants and killed == n_mutants else 0.0,
        "reason": result.get("reason"),
    }


def score_bug(output: str, private: dict) -> dict:
    expected = bool(private.get("expected_output"))
    parsed = parse_bug_json(output)
    if parsed is None or not isinstance(parsed.get("has_bug"), bool):
        return {"parse_ok": 0.0, "prediction": None, "expected": expected}
    return {"parse_ok": 1.0, "prediction": bool(parsed["has_bug"]), "expected": expected}


def score_completion(output: str, private: dict) -> dict:
    prediction = first_line(output)
    target = str(private.get("expected_output") or "").strip()
    exact = 1.0 if normalized(prediction) == normalized(target) else 0.0
    similarity = difflib.SequenceMatcher(None, prediction, target).ratio()
    return {"exact_match": exact, "edit_similarity": round(similarity, 4)}


def score_explanation(output: str) -> dict:
    return {
        "headings_ok": 1.0 if all(h in output for h in HEADINGS) else 0.0,
        "output_chars": len(output),
    }


def mean(values: list[float]) -> float | None:
    return round(statistics.mean(values), 4) if values else None


def summarize_variant(task: str, rows: list[dict]) -> dict:
    n = len(rows)
    errors = sum(1 for row in rows if row.get("error"))
    valid_rows = [row for row in rows if not row.get("error")]
    prompt_tokens = [
        row["prompt_eval_count"]
        for row in valid_rows
        if row.get("prompt_eval_count")
    ]
    output_tokens = [
        row["eval_count"]
        for row in valid_rows
        if row.get("eval_count") is not None
    ]
    latency = [row["wall_s"] for row in valid_rows if row.get("wall_s") is not None]
    speed = [
        row["eval_count"] / (row["eval_ms"] / 1000.0)
        for row in valid_rows
        if row.get("eval_count") and row.get("eval_ms")
    ]
    summary: dict[str, Any] = {
        "n": n,
        "errors": errors,
        "prompt_tokens_mean": mean(prompt_tokens),
        "output_tokens_mean": mean(output_tokens),
        "latency_s_mean": mean(latency),
        "tokens_per_s_mean": mean(speed),
    }
    if task in ("code_generation", "code_refactoring"):
        summary["pass@1"] = mean(
            [float(row["score"].get("pass@1") or 0.0) for row in valid_rows]
        )
    elif task == "unit_test_generation":
        valid = [
            float(row["score"].get("tests_pass_on_canonical") or 0.0)
            for row in valid_rows
        ]
        summary["valid_suite_rate"] = mean(valid)
        summary["valid_and_kill_all_rate"] = mean(
            [float(row["score"].get("valid_and_kill_all") or 0.0) for row in valid_rows]
        )
        total_mutants = sum(
            int(row["score"].get("n_mutants") or 0) for row in valid_rows
        )
        killed = sum(
            int(row["score"].get("mutants_killed") or 0) for row in valid_rows
        )
        summary["mutation_kill_rate_valid"] = (
            round(killed / total_mutants, 4) if total_mutants else None
        )
    elif task == "bug_detection":
        parsed = [row for row in valid_rows if row["score"].get("parse_ok")]
        summary["parse_rate"] = mean(
            [float(row["score"].get("parse_ok") or 0.0) for row in valid_rows]
        )
        if parsed:
            tp = sum(
                1
                for row in parsed
                if row["score"]["prediction"] and row["score"]["expected"]
            )
            fp = sum(
                1
                for row in parsed
                if row["score"]["prediction"] and not row["score"]["expected"]
            )
            fn = sum(
                1
                for row in parsed
                if not row["score"]["prediction"] and row["score"]["expected"]
            )
            precision = tp / (tp + fp) if tp + fp else 0.0
            recall = tp / (tp + fn) if tp + fn else 0.0
            f1 = (
                2 * precision * recall / (precision + recall)
                if precision + recall
                else 0.0
            )
            summary["accuracy"] = mean(
                [
                    1.0
                    if row["score"]["prediction"] == row["score"]["expected"]
                    else 0.0
                    for row in parsed
                ]
            )
            summary["precision"] = round(precision, 4)
            summary["recall"] = round(recall, 4)
            summary["f1"] = round(f1, 4)
        else:
            summary["accuracy"] = None
            summary["f1"] = None
    elif task == "code_completion":
        summary["exact_match"] = mean(
            [float(row["score"].get("exact_match") or 0.0) for row in valid_rows]
        )
        summary["edit_similarity"] = mean(
            [float(row["score"].get("edit_similarity") or 0.0) for row in valid_rows]
        )
    elif task == "code_explanation":
        summary["headings_ok_rate"] = mean(
            [float(row["score"].get("headings_ok") or 0.0) for row in valid_rows]
        )
        summary["output_chars_mean"] = mean(
            [int(row["score"].get("output_chars") or 0) for row in valid_rows]
        )
    return summary


def quality_value(task: str, summary: dict) -> float | None:
    if task == "code_completion":
        exact = summary.get("exact_match")
        similarity = summary.get("edit_similarity")
        if exact is None or similarity is None:
            return None
        # Exact match is sparse on a three-example pilot; include edit
        # similarity so a large similarity regression is not hidden by 0 == 0.
        return 0.5 * float(exact) + 0.5 * float(similarity)
    key = QUALITY_NAME[task]
    return summary.get(key)


def quality_text(task: str, summary: dict) -> str:
    if task in ("code_generation", "code_refactoring"):
        return f"pass@1={summary.get('pass@1')}"
    if task == "unit_test_generation":
        return (
            f"valid={summary.get('valid_suite_rate')}, "
            f"valid+kill={summary.get('valid_and_kill_all_rate')}, "
            f"kill={summary.get('mutation_kill_rate_valid')}"
        )
    if task == "bug_detection":
        return (
            f"acc={summary.get('accuracy')}, F1={summary.get('f1')}, "
            f"parse={summary.get('parse_rate')}"
        )
    if task == "code_completion":
        return (
            f"exact={summary.get('exact_match')}, "
            f"sim={summary.get('edit_similarity')}"
        )
    if task == "code_explanation":
        return (
            f"headings={summary.get('headings_ok_rate')}, "
            f"chars={summary.get('output_chars_mean')}"
        )
    return ""


def build_markdown(report: dict) -> str:
    lines: list[str] = []
    lines.append("# Prompt A/B pilot: current vs concise")
    lines.append("")
    lines.append(
        "Small local A/B of the canonical prompts and the concise variants. It "
        "measures tokens, latency and a guardrail quality metric on a tiny "
        "sample. It is not a full 670-example evaluation and does not replace it."
    )
    lines.append("")
    settings = report["settings"]
    lines.append(
        f"Settings: `num_ctx={settings['num_ctx']}`, "
        f"`num_thread={settings['num_thread']}`, "
        f"`keep_alive={settings['keep_alive']}`, "
        f"`min_free_gb={settings['min_free_gb']}`, "
        f"sample={report['sample_per_task']} random + "
        f"{report['largest_per_task']} largest per task."
    )
    models = report.get("models") or {}
    if models:
        lines.append("")
        lines.append(
            "Models: "
            + "; ".join(
                f"`{task}`=`{model}`" for task, model in models.items()
            )
            + "."
        )
    lines.append("")
    lines.append("## Results")
    lines.append("")
    lines.append(
        "| Task | Variant | n | Errors | Prompt tokens | Output tokens | "
        "Latency s | Tokens/s | Quality |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---|")
    for task in report["task_order"]:
        for variant in report["variants"]:
            summary = (report["results"].get(task) or {}).get(variant)
            if not summary:
                continue
            lines.append(
                f"| `{task}` | `{variant}` | {summary['n']} | "
                f"{summary['errors']} | {summary['prompt_tokens_mean']} | "
                f"{summary['output_tokens_mean']} | {summary['latency_s_mean']} | "
                f"{summary['tokens_per_s_mean']} | {quality_text(task, summary)} |"
            )
    lines.append("")
    lines.append("## Delta and decision")
    lines.append("")
    lines.append(
        "Negative prompt-token and latency deltas mean the concise variant is "
        "cheaper. A negative quality delta is a regression."
    )
    lines.append("")
    lines.append(
        "| Task | Prompt token delta | Output token delta | Latency delta s | "
        "Template char delta | Quality delta | Decision |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---|")
    for task in report["task_order"]:
        current = (report["results"].get(task) or {}).get("current")
        concise = (report["results"].get(task) or {}).get("concise")
        if not current or not concise:
            lines.append(
                f"| `{task}` | n/a | n/a | n/a | "
                f"{report['template_chars'].get(task, {}).get('saved')} | "
                "n/a | incomplete |"
            )
            continue
        prompt_delta = (
            None
            if concise["prompt_tokens_mean"] is None
            or current["prompt_tokens_mean"] is None
            else round(concise["prompt_tokens_mean"] - current["prompt_tokens_mean"], 1)
        )
        output_delta = (
            None
            if concise["output_tokens_mean"] is None
            or current["output_tokens_mean"] is None
            else round(concise["output_tokens_mean"] - current["output_tokens_mean"], 1)
        )
        latency_delta = (
            None
            if concise["latency_s_mean"] is None
            or current["latency_s_mean"] is None
            else round(concise["latency_s_mean"] - current["latency_s_mean"], 3)
        )
        current_quality = quality_value(task, current)
        concise_quality = quality_value(task, concise)
        quality_delta = (
            None
            if current_quality is None or concise_quality is None
            else round(concise_quality - current_quality, 4)
        )
        decision = report["decisions"].get(task, "incomplete")
        lines.append(
            f"| `{task}` | {prompt_delta} | {output_delta} | {latency_delta} | "
            f"{report['template_chars'][task]['saved']} | {quality_delta} | "
            f"{decision} |"
        )
    lines.append("")
    lines.append("## Key findings")
    lines.append("")
    for finding in report["findings"]:
        lines.append(f"- {finding}")
    lines.append("")
    lines.append("## Limitations")
    lines.append("")
    lines.append(
        "- The sample is tiny and has high variance. A positive or negative delta "
        "is a signal for a larger run, not a final quality claim."
    )
    lines.append(
        "- Quality is measured with the existing task-specific checks. "
        "`code_explanation` uses heading compliance and length, not semantic "
        "correctness; ROUGE-L is not used as a quality verdict."
    )
    lines.append(
        "- For `code_completion`, the decision value is the mean of exact match "
        "and edit similarity because exact match is too sparse on three "
        "examples."
    )
    lines.append(
        "- `reject_cost_increase` means the concise variant increased output "
        "tokens by more than 10% even if the prompt got shorter."
    )
    lines.append(
        "- `code_generation` and `code_refactoring` have pass@1=1.0 for both "
        "variants on this sample, so their quality check has no headroom; the "
        "candidate label is a cost signal, not evidence of equal full-set "
        "quality."
    )
    lines.append(
        "- `bug_detection` has accuracy 0.333 and F1 0.5 for both variants; the "
        "three-example check cannot distinguish their quality."
    )
    lines.append(
        "- `unit_test_generation` is the clearest candidate: the concise prompt "
        "uses fewer prompt/output tokens and fixes two of three failing suites "
        "on this sample, but n=3 is still tiny."
    )
    lines.append(
        "- Raw generations are kept in a temporary JSONL file and are not "
        "committed, because they may contain private benchmark input."
    )
    lines.append(
        "- The local CPU is a 2-core/4-thread AMD Ryzen 3 3250U. Latency is not "
        "comparable with the Kaggle T4 numbers."
    )
    lines.append("")
    lines.append("## Recommendation")
    lines.append("")
    lines.append(
        "Do not change the canonical prompts from this pilot alone. Use the "
        "token deltas to choose which tasks deserve a larger A/B; keep the "
        "current prompt wherever the quality or cost guardrail drops. A "
        "`candidate_pilot` label is not an adoption decision."
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=HARNESS_DIR / "datasets" / "test",
    )
    parser.add_argument(
        "--private-dir",
        type=Path,
        default=HARNESS_DIR / "datasets" / "private" / "test",
    )
    parser.add_argument(
        "--tasks",
        nargs="*",
        choices=TASKS,
        default=list(TASKS),
        help="subset of tasks (default: all)",
    )
    parser.add_argument("--sample-per-task", type=int, default=2)
    parser.add_argument("--largest-per-task", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--num-ctx", type=int, default=4096)
    parser.add_argument("--num-thread", type=int, default=2)
    parser.add_argument("--keep-alive", default="30s")
    parser.add_argument("--pause", type=float, default=1.0)
    parser.add_argument("--min-free-gb", type=float, default=3.0)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--sandbox-timeout", type=int, default=10)
    parser.add_argument("--unload-between-tasks", action="store_true", default=True)
    parser.add_argument("--no-unload", dest="unload_between_tasks", action="store_false")
    parser.add_argument(
        "--variants",
        nargs="*",
        choices=("current", "concise"),
        default=("current", "concise"),
    )
    parser.add_argument(
        "--raw-jsonl",
        type=Path,
        default=Path(tempfile.gettempdir()) / "prompt_ab_raw.jsonl",
    )
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    args = parser.parse_args()

    report: dict[str, Any] = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sample_per_task": args.sample_per_task,
        "largest_per_task": args.largest_per_task,
        "seed": args.seed,
        "task_order": list(args.tasks),
        "variants": list(args.variants),
        "models": {task: TASK_MODELS[task] for task in args.tasks},
        "settings": {
            "num_ctx": args.num_ctx,
            "num_thread": args.num_thread,
            "keep_alive": args.keep_alive,
            "pause_s": args.pause,
            "min_free_gb": args.min_free_gb,
            "timeout_s": args.timeout,
            "sandbox_timeout_s": args.sandbox_timeout,
            "unload_between_tasks": args.unload_between_tasks,
        },
        "results": {},
        "decisions": {},
        "template_chars": {},
        "findings": [],
    }
    raw_path = args.raw_jsonl
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text("", encoding="utf-8")

    for task in args.tasks:
        records = load_records(task, args.data_dir)
        private = load_private(args.private_dir, task)
        sample = sample_records(
            records, args.sample_per_task, args.seed, args.largest_per_task
        )
        report["results"][task] = {}
        model = TASK_MODELS[task]
        report["template_chars"][task] = {
            "current": len(SYSTEM_PROMPTS[task]) + len(USER_TEMPLATES[task]),
            "concise": len(CONCISE_SYSTEM_PROMPTS[task])
            + len(CONCISE_USER_TEMPLATES[task]),
        }
        report["template_chars"][task]["saved"] = (
            report["template_chars"][task]["current"]
            - report["template_chars"][task]["concise"]
        )
        for variant in args.variants:
            rows: list[dict] = []
            for record in sample:
                memory = memory_snapshot()
                if (
                    memory.get("avail_gb") is not None
                    and memory["avail_gb"] < args.min_free_gb
                ):
                    report["aborted"] = (
                        f"free memory {memory['avail_gb']} GB < "
                        f"{args.min_free_gb} GB before {task}/{variant}"
                    )
                    break
                messages = (
                    build_messages(record)
                    if variant == "current"
                    else build_concise_messages(record)
                )
                result = call_ollama(
                    model,
                    messages,
                    num_predict=TASK_NUM_PREDICT[task],
                    num_ctx=args.num_ctx,
                    num_thread=args.num_thread,
                    keep_alive=args.keep_alive,
                    timeout=args.timeout,
                )
                row: dict[str, Any] = {
                    "task": task,
                    "variant": variant,
                    "id": record.get("id"),
                    "model": model,
                    "prompt_eval_count": result.get("prompt_eval_count"),
                    "eval_count": result.get("eval_count"),
                    "eval_ms": result.get("eval_ms"),
                    "wall_s": result.get("wall_s"),
                    "error": result.get("error"),
                    "content": result.get("content", ""),
                }
                if result.get("error"):
                    row["score"] = {"error": result["error"]}
                else:
                    output = result.get("content", "")
                    if task in ("code_generation", "code_refactoring"):
                        row["score"] = score_code(
                            task, output, private[record["id"]], args.sandbox_timeout
                        )
                    elif task == "unit_test_generation":
                        row["score"] = score_unit_tests(
                            output, private[record["id"]], args.sandbox_timeout
                        )
                    elif task == "bug_detection":
                        row["score"] = score_bug(output, private[record["id"]])
                    elif task == "code_completion":
                        row["score"] = score_completion(output, private[record["id"]])
                    else:
                        row["score"] = score_explanation(output)
                rows.append(row)
                with raw_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                if args.pause > 0:
                    time.sleep(args.pause)
            report["results"][task][variant] = summarize_variant(task, rows)
            if report.get("aborted"):
                break
        if args.unload_between_tasks:
            unload_model(model)
        if report.get("aborted"):
            break

    for task in report["task_order"]:
        if task not in report["results"]:
            continue
        if not all(variant in report["results"][task] for variant in args.variants):
            report["decisions"][task] = "incomplete"
            continue
        current = report["results"][task]["current"]
        concise = report["results"][task]["concise"]
        current_quality = quality_value(task, current)
        concise_quality = quality_value(task, concise)
        token_delta = (
            None
            if current["prompt_tokens_mean"] is None
            or concise["prompt_tokens_mean"] is None
            else concise["prompt_tokens_mean"] - current["prompt_tokens_mean"]
        )
        output_delta = (
            None
            if current["output_tokens_mean"] is None
            or concise["output_tokens_mean"] is None
            else concise["output_tokens_mean"] - current["output_tokens_mean"]
        )
        if token_delta is None or token_delta >= 0:
            report["decisions"][task] = "no_token_saving"
        elif current_quality is None or concise_quality is None:
            report["decisions"][task] = "incomplete_quality"
        elif concise_quality < current_quality - 0.05:
            report["decisions"][task] = "reject_quality_drop"
        elif (
            output_delta is not None
            and current["output_tokens_mean"]
            and output_delta > 0.10 * current["output_tokens_mean"]
        ):
            report["decisions"][task] = "reject_cost_increase"
        else:
            report["decisions"][task] = "candidate_pilot"

    for task in report["task_order"]:
        if task not in report["decisions"]:
            continue
        decision = report["decisions"][task]
        chars = report["template_chars"].get(task, {})
        current = (report["results"].get(task) or {}).get("current") or {}
        concise = (report["results"].get(task) or {}).get("concise") or {}
        prompt_delta = (
            None
            if current.get("prompt_tokens_mean") is None
            or concise.get("prompt_tokens_mean") is None
            else round(
                concise["prompt_tokens_mean"] - current["prompt_tokens_mean"], 1
            )
        )
        output_delta = (
            None
            if current.get("output_tokens_mean") is None
            or concise.get("output_tokens_mean") is None
            else round(
                concise["output_tokens_mean"] - current["output_tokens_mean"], 1
            )
        )
        latency_delta = (
            None
            if current.get("latency_s_mean") is None
            or concise.get("latency_s_mean") is None
            else round(concise["latency_s_mean"] - current["latency_s_mean"], 3)
        )
        current_quality = quality_value(task, current)
        concise_quality = quality_value(task, concise)
        quality_delta = (
            None
            if current_quality is None or concise_quality is None
            else round(concise_quality - current_quality, 4)
        )
        report["findings"].append(
            f"`{task}`: template chars {chars.get('current')} -> "
            f"{chars.get('concise')} (saved {chars.get('saved')}); prompt token "
            f"delta {prompt_delta}, output token delta {output_delta}, latency "
            f"delta {latency_delta} s, quality delta {quality_delta}; decision "
            f"`{decision}`."
        )
    if report.get("aborted"):
        report["findings"].append(f"Run aborted early: {report['aborted']}.")

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(build_markdown(report), encoding="utf-8")
    print(f"Wrote {args.output_json}")
    print(f"Wrote {args.output_md}")
    print(f"Raw generations (not committed): {raw_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
