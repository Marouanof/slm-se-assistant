"""Audit prompt size and token usage for the six benchmark tasks.

This script does not install anything and does not run a full benchmark. It
combines three cheap measurements:

1. character/word statistics of the committed prompt templates and test inputs;
2. Ollama ``prompt_eval_count`` on a small deterministic sample per task;
3. the existing full-run Q4_K_M input/output token and latency means.

The goal is to identify where prompt/context optimization can plausibly help.
No raw test input or model output is written to the report.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import random
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
HARNESS_DIR = HERE.parents[1]
sys.path.insert(0, str(HARNESS_DIR / "prompts"))

from prompt_registry import SYSTEM_PROMPTS, build_messages  # noqa: E402


OLLAMA_BASE = "http://127.0.0.1:11434"
OLLAMA_CHAT_URL = OLLAMA_BASE + "/api/chat"
OLLAMA_GENERATE_URL = OLLAMA_BASE + "/api/generate"


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def memory_snapshot() -> dict:
    """Return physical memory in GB on Windows, or an empty dict elsewhere."""
    if not hasattr(ctypes, "windll"):
        return {}
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return {}
    return {
        "total_gb": round(status.ullTotalPhys / 1e9, 2),
        "avail_gb": round(status.ullAvailPhys / 1e9, 2),
        "percent_used": int(status.dwMemoryLoad),
    }


TASKS = (
    "code_generation",
    "bug_detection",
    "code_completion",
    "code_refactoring",
    "code_explanation",
    "unit_test_generation",
)
TASK_MODELS = {
    "code_generation": "slm-qwen3-base:q4_k_m",
    "bug_detection": "slm-qwen3-base:q4_k_m",
    "code_completion": "slm-qwen3-base:q4_k_m",
    "code_refactoring": "slm-qwen15-sft-v3:q4_k_m",
    "code_explanation": "slm-qwen15-sft-v3:q4_k_m",
    "unit_test_generation": "slm-qwen15-sft-v3:q4_k_m",
}


def load_records(task: str, data_dir: Path) -> list[dict]:
    path = data_dir / f"{task}.jsonl"
    rows: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def sample_records(
    records: list[dict], count: int, seed: int, largest: int
) -> list[dict]:
    """Return a deterministic random sample plus the largest user inputs.

    The largest examples matter for context sizing: a random sample can miss
    the long bug-detection functions and make ``num_ctx`` look cheaper than it
    is.
    """
    rng = random.Random(seed)
    chosen = rng.sample(records, min(count, len(records)))
    by_id = {row.get("id"): row for row in chosen}
    if largest > 0:
        ordered = sorted(
            records,
            key=lambda row: len(build_messages(row)[1]["content"]),
            reverse=True,
        )
        for row in ordered[:largest]:
            by_id[row.get("id")] = row
    return sorted(by_id.values(), key=lambda row: row.get("id", ""))


def char_summary(values: list[int]) -> dict:
    if not values:
        return {}
    return {
        "mean": round(statistics.mean(values), 1),
        "median": round(statistics.median(values), 1),
        "min": min(values),
        "max": max(values),
    }


def token_summary(values: list[int]) -> dict:
    if not values:
        return {}
    ordered = sorted(values)
    p95_index = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
    return {
        "mean": round(statistics.mean(values), 1),
        "median": round(statistics.median(values), 1),
        "p95": ordered[p95_index],
        "min": min(values),
        "max": max(values),
    }


def ollama_chat(
    model: str,
    messages: list[dict],
    *,
    num_ctx: int,
    num_thread: int,
    keep_alive: str,
    timeout: int = 300,
) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "keep_alive": keep_alive,
        "options": {
            "temperature": 0,
            "num_predict": 1,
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
        "prompt_eval_count": data.get("prompt_eval_count"),
        "eval_count": data.get("eval_count"),
        "prompt_eval_ms": round((data.get("prompt_eval_duration") or 0) / 1e6, 1),
        "eval_ms": round((data.get("eval_duration") or 0) / 1e6, 1),
        "total_s": round((data.get("total_duration") or 0) / 1e9, 3),
        "wall_s": round(time.time() - started, 3),
    }


def unload_model(model: str, timeout: int = 60) -> dict:
    """Ask Ollama to unload a model; used between tasks to avoid two runners."""
    payload = {
        "model": model,
        "prompt": "",
        "stream": False,
        "keep_alive": 0,
    }
    request = urllib.request.Request(
        OLLAMA_GENERATE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    return {"ok": True}


def load_existing_q4(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, dict] = {}
    for profile in data.get("profiles", []):
        for task, metrics in (profile.get("metrics") or {}).items():
            out[task] = {
                "profile": profile.get("profile"),
                "input_tokens_mean": metrics.get("input_tokens_mean"),
                "output_tokens_mean": metrics.get("output_tokens_mean"),
                "latency_s_mean": metrics.get("latency_s_mean"),
                "tokens_per_s_mean": metrics.get("tokens_per_s_mean"),
                "input_truncated": metrics.get("input_truncated"),
                "n": metrics.get("n"),
            }
    return out


def build_markdown(audit: dict) -> str:
    lines: list[str] = []
    lines.append("# Prompt and token audit")
    lines.append("")
    lines.append(
        "Cheap audit of the six benchmark prompts. Token counts come from a small "
        "deterministic Ollama sample per task; full-run token and latency means "
        "come from the existing Q4_K_M evaluation. No model was fine-tuned and no "
        "test input or model output is reproduced here."
    )
    lines.append("")
    lines.append(
        f"Sample: {audit['sample_per_task']} random plus "
        f"{audit['largest_per_task']} largest-input examples per task, seed "
        f"{audit['seed']}. Ollama endpoint: `{audit['ollama_url']}`."
    )
    lines.append("")
    settings = audit.get("settings") or {}
    if settings:
        lines.append("Safety settings for the local run:")
        lines.append("")
        lines.append(
            f"- `num_ctx={settings.get('num_ctx')}`, "
            f"`num_thread={settings.get('num_thread')}`, "
            f"`num_predict={settings.get('num_predict')}`."
        )
        lines.append(
            f"- `keep_alive={settings.get('keep_alive')}`, unload between tasks="
            f"`{settings.get('unload_between_tasks')}`, pause "
            f"`{settings.get('pause_s')}` s, timeout "
            f"`{settings.get('timeout_s')}` s."
        )
        lines.append(
            f"- Abort if free physical memory drops below "
            f"`{settings.get('min_free_gb')}` GB."
        )
        lines.append("")
    lines.append("## Task summary")
    lines.append("")
    lines.append(
        "| Task | Model | Prompt tokens (sample) | System+template | User content | "
        "Instruction share | Local prompt ms (mean) | Local prompt ms (p95) | "
        "Q4 input (Kaggle) | Q4 output (Kaggle) | Q4 latency s (Kaggle) | Q4 tok/s (Kaggle) |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for task in audit["task_order"]:
        item = audit["tasks"].get(task)
        if not item:
            continue
        tokens = item.get("tokens") or {}
        prompt_ms = item.get("prompt_eval_ms") or {}
        existing = item.get("existing_q4") or {}
        instruction_share = item.get("instruction_share")
        lines.append(
            f"| `{task}` | `{item['model']}` | "
            f"{tokens.get('mean', 'n/a')} | "
            f"{item.get('system_tokens', 'n/a')} | "
            f"{item.get('user_tokens_mean', 'n/a')} | "
            f"{'n/a' if instruction_share is None else f'{100.0 * instruction_share:.1f}%'} | "
            f"{prompt_ms.get('mean', 'n/a')} | "
            f"{prompt_ms.get('p95', 'n/a')} | "
            f"{existing.get('input_tokens_mean', 'n/a')} | "
            f"{existing.get('output_tokens_mean', 'n/a')} | "
            f"{existing.get('latency_s_mean', 'n/a')} | "
            f"{existing.get('tokens_per_s_mean', 'n/a')} |"
        )
    lines.append("")
    lines.append(
        "The local prompt-eval times are CPU-only Ollama measurements and are not "
        "comparable with the Kaggle T4 latency column. The Kaggle columns come "
        "from the existing full Q4_K_M run."
    )
    lines.append("")
    lines.append("## Character statistics")
    lines.append("")
    lines.append("| Task | System chars | User chars (mean) | User chars (p95) | User chars (max) |")
    lines.append("|---|---:|---:|---:|---:|")
    for task in audit["task_order"]:
        item = audit["tasks"].get(task)
        if not item:
            continue
        chars = item["chars"]
        lines.append(
            f"| `{task}` | {chars['system_chars']} | "
            f"{chars['user_chars']['mean']} | "
            f"{chars['user_chars']['p95']} | "
            f"{chars['user_chars']['max']} |"
        )
    lines.append("")
    lines.append("## Observations")
    lines.append("")
    for observation in audit["observations"]:
        lines.append(f"- {observation}")
    lines.append("")
    lines.append("## Limitations")
    lines.append("")
    lines.append(
        "- The Ollama token count uses the deployed chat template and Q4_K_M "
        "models; it is not a tokenizer-only count."
    )
    lines.append(
        "- The sample is small. It is enough to locate expensive tasks, not to "
        "estimate pass@1 changes."
    )
    lines.append(
        "- Existing full-run means come from the Kaggle Q4 evaluation and are "
        "shown for context; they are not recomputed here."
    )
    lines.append(
        "- Token reduction is not a quality result. A 3-example/task pilot A/B "
        "is in `optimization/prompt_ab.md`; a larger A/B is still required "
        "before adopting a variant."
    )
    lines.append("")
    lines.append("## Next experiments")
    lines.append("")
    lines.append(
        "1. The concise variants were compared in a 3-example/task pilot "
        "(`optimization/prompt_ab.md`). Run a larger stratified A/B before "
        "adopting any variant."
    )
    lines.append(
        "2. Test `num_ctx` 2048 and 8192 against the 4096 used here to measure "
        "latency and memory effects; the observed prompts are far below 8192 "
        "tokens."
    )
    lines.append(
        "3. Test output-length constraints on tasks with high output-token means, "
        "especially `code_generation` and `unit_test_generation`."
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
        "--q4-summary",
        type=Path,
        default=HARNESS_DIR.parent / "current" / "quantization" / "q4_eval_summary.json",
    )
    parser.add_argument("--sample-per-task", type=int, default=2)
    parser.add_argument("--largest-per-task", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--tasks",
        nargs="*",
        choices=TASKS,
        default=list(TASKS),
        help="subset of tasks to audit (default: all)",
    )
    parser.add_argument("--num-ctx", type=int, default=4096)
    parser.add_argument("--num-thread", type=int, default=2)
    parser.add_argument("--keep-alive", default="30s")
    parser.add_argument("--pause", type=float, default=1.0)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--min-free-gb", type=float, default=3.0)
    parser.add_argument("--unload-between-tasks", action="store_true", default=True)
    parser.add_argument("--no-unload", dest="unload_between_tasks", action="store_false")
    parser.add_argument("--no-ollama", action="store_true")
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    args = parser.parse_args()

    existing = load_existing_q4(args.q4_summary)
    audit = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ollama_url": OLLAMA_CHAT_URL,
        "sample_per_task": args.sample_per_task,
        "largest_per_task": args.largest_per_task,
        "seed": args.seed,
        "task_order": list(args.tasks),
        "settings": {
            "num_ctx": args.num_ctx,
            "num_thread": args.num_thread,
            "num_predict": 1,
            "keep_alive": args.keep_alive,
            "pause_s": args.pause,
            "timeout_s": args.timeout,
            "min_free_gb": args.min_free_gb,
            "unload_between_tasks": args.unload_between_tasks,
        },
        "tasks": {},
        "observations": [],
    }
    for task in args.tasks:
        records = load_records(task, args.data_dir)
        sample = sample_records(
            records, args.sample_per_task, args.seed, args.largest_per_task
        )
        system = SYSTEM_PROMPTS[task]
        user_chars = [len(build_messages(record)[1]["content"]) for record in records]
        item = {
            "model": TASK_MODELS[task],
            "n_records": len(records),
            "sample_ids": [record.get("id") for record in sample],
            "chars": {
                "system_chars": len(system),
                "user_chars": {
                    **char_summary(user_chars),
                    "p95": sorted(user_chars)[min(len(user_chars) - 1, int(round(0.95 * (len(user_chars) - 1))))],
                },
            },
            "existing_q4": existing.get(task, {}),
            "errors": [],
        }
        if not args.no_ollama:
            model = TASK_MODELS[task]
            item["memory_before"] = memory_snapshot()
            if (
                item["memory_before"].get("avail_gb") is not None
                and item["memory_before"]["avail_gb"] < args.min_free_gb
            ):
                item["errors"].append(
                    {
                        "scope": "memory",
                        "error": (
                            f"free memory {item['memory_before']['avail_gb']} GB "
                            f"< {args.min_free_gb} GB; aborting before {task}"
                        ),
                    }
                )
                audit["tasks"][task] = item
                audit["aborted"] = f"low memory before {task}"
                break
            system_messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": "x"},
            ]
            baseline = ollama_chat(
                model,
                system_messages,
                num_ctx=args.num_ctx,
                num_thread=args.num_thread,
                keep_alive=args.keep_alive,
                timeout=args.timeout,
            )
            system_tokens = baseline.get("prompt_eval_count")
            if baseline.get("error"):
                item["errors"].append({"scope": "system", "error": baseline["error"]})
            full_counts: list[int] = []
            prompt_ms: list[float] = []
            wall_ms: list[float] = []
            user_token_estimates: list[int] = []
            for record in sample:
                before = memory_snapshot()
                if (
                    before.get("avail_gb") is not None
                    and before["avail_gb"] < args.min_free_gb
                ):
                    item["errors"].append(
                        {
                            "scope": record.get("id"),
                            "error": (
                                f"free memory {before['avail_gb']} GB "
                                f"< {args.min_free_gb} GB; stopping"
                            ),
                        }
                    )
                    audit["aborted"] = f"low memory before {record.get('id')}"
                    break
                result = ollama_chat(
                    model,
                    build_messages(record),
                    num_ctx=args.num_ctx,
                    num_thread=args.num_thread,
                    keep_alive=args.keep_alive,
                    timeout=args.timeout,
                )
                if result.get("error"):
                    item["errors"].append(
                        {"scope": record.get("id"), "error": result["error"]}
                    )
                    continue
                count = result.get("prompt_eval_count")
                if count is not None:
                    full_counts.append(count)
                    if system_tokens is not None:
                        user_token_estimates.append(max(0, count - system_tokens))
                prompt_ms.append(result.get("prompt_eval_ms") or 0.0)
                wall_ms.append((result.get("wall_s") or 0.0) * 1000.0)
                if args.pause > 0:
                    time.sleep(args.pause)
            item["system_tokens"] = system_tokens
            item["tokens"] = token_summary(full_counts)
            item["user_tokens_mean"] = (
                round(statistics.mean(user_token_estimates), 1)
                if user_token_estimates
                else None
            )
            item["prompt_eval_ms"] = token_summary([int(round(v)) for v in prompt_ms])
            item["wall_ms"] = token_summary([int(round(v)) for v in wall_ms])
            item["memory_after"] = memory_snapshot()
            if system_tokens and item["tokens"].get("mean"):
                item["instruction_share"] = round(
                    system_tokens / item["tokens"]["mean"], 4
                )
            if args.unload_between_tasks:
                unload = unload_model(model)
                item["unload"] = unload
                if unload.get("error"):
                    item["errors"].append({"scope": "unload", "error": unload["error"]})
        audit["tasks"][task] = item
        if audit.get("aborted"):
            break

    observations: list[str] = []
    max_prompt = 0
    max_user_chars = 0
    for task in audit["task_order"]:
        item = audit["tasks"].get(task)
        if not item:
            continue
        tokens = item.get("tokens") or {}
        existing_item = item.get("existing_q4") or {}
        max_prompt = max(max_prompt, tokens.get("max", 0) or 0)
        max_user_chars = max(
            max_user_chars, item["chars"]["user_chars"].get("max", 0) or 0
        )
        if item.get("instruction_share") is not None:
            observations.append(
                f"`{task}`: system+template is about "
                f"{100.0 * item['instruction_share']:.1f}% of the sampled prompt "
                f"({item.get('system_tokens')} tokens)."
            )
        if existing_item.get("output_tokens_mean") and existing_item.get("input_tokens_mean"):
            ratio = existing_item["output_tokens_mean"] / existing_item["input_tokens_mean"]
            observations.append(
                f"`{task}`: output/input token ratio is {ratio:.2f} "
                f"({existing_item['output_tokens_mean']:.1f} output vs "
                f"{existing_item['input_tokens_mean']:.1f} input on the full Q4 run)."
            )
        if existing_item.get("input_truncated") is not None:
            observations.append(
                f"`{task}`: full Q4 run reports `input_truncated="
                f"{existing_item['input_truncated']}`."
            )
    ctx = (audit.get("settings") or {}).get("num_ctx", 8192)
    observations.append(
        f"Full-dataset maximum user input is {max_user_chars} characters; the "
        f"largest successfully measured prompt is {max_prompt} tokens. This audit used "
        f"`num_ctx={ctx}`. The full Q4 run used 8192 and reports zero truncated "
        "inputs; if 4096 is kept, verify the longest prompt explicitly."
    )
    observations.append(
        "Local Ollama prompt-eval latency is CPU-only and much higher than the "
        "Kaggle T4 latency; use it for deployment planning, not as a quality "
        "metric."
    )
    free_values = [
        item.get("memory_before", {}).get("avail_gb")
        for item in audit["tasks"].values()
        if item.get("memory_before", {}).get("avail_gb") is not None
    ]
    if free_values:
        observations.append(
            f"Minimum free physical memory observed before a call was "
            f"{min(free_values)} GB; the guard threshold was "
            f"{(audit.get('settings') or {}).get('min_free_gb')} GB."
        )
    timeout_errors = [
        error
        for item in audit["tasks"].values()
        for error in item.get("errors", [])
        if "timed out" in str(error.get("error", "")).lower()
    ]
    if timeout_errors:
        observations.append(
            f"{len(timeout_errors)} call(s) timed out; the largest prompt may be "
            "missing from the sample, so the reported maximum is a lower bound."
        )
    if audit.get("aborted"):
        observations.append(f"Run aborted early: {audit['aborted']}.")
    audit["observations"] = observations

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(build_markdown(audit), encoding="utf-8")
    print(f"Wrote {args.output_json}")
    print(f"Wrote {args.output_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
