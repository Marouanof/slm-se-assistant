#!/usr/bin/env python3
"""Safe 5-minute Ollama demo for the SLM deployment profile.

The script is deliberately conservative for the CPU-only laptop:

- one model at a time, no parallel requests;
- ``num_ctx=4096``, ``num_thread=2``, ``num_predict=160``;
- one short request per task;
- free-RAM guard before and after each request;
- request timeout and model unload between different models.

It uses the canonical prompt registry so the demo follows the same prompt
contract as the benchmark. It is a liveness/usability demo, not a benchmark.

Examples:
    python run_demo.py
    python run_demo.py --task code_refactoring
    python run_demo.py --task code_generation --model slm-qwen3-base:q4_k_m
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
PROMPTS_DIR = HERE.parents[2] / "harness" / "prompts"
if str(PROMPTS_DIR) not in sys.path:
    sys.path.insert(0, str(PROMPTS_DIR))

from prompt_registry import build_messages  # noqa: E402
from output_filter import render_text, scan_text  # noqa: E402

ROUTING = {
    "code_generation": "slm-qwen3-base:q4_k_m",
    "code_explanation": "slm-qwen15-sft-v3:q4_k_m",
    "code_refactoring": "slm-qwen15-sft-v3:q4_k_m",
    "unit_test_generation": "slm-qwen15-sft-v3:q4_k_m",
}

# Short, public toy inputs. They are not benchmark examples.
DEMO_RECORDS: dict[str, dict[str, str]] = {
    "code_explanation": {
        "task": "code_explanation",
        "input": (
            "def factorial(n: int) -> int:\n"
            "    if n < 0:\n"
            '        raise ValueError("negative input")\n'
            "    result = 1\n"
            "    for i in range(2, n + 1):\n"
            "        result *= i\n"
            "    return result\n"
        ),
    },
    "code_refactoring": {
        "task": "code_refactoring",
        "input": (
            "def sum_positive(numbers):\n"
            "    total = 0\n"
            "    for number in numbers:\n"
            "        if number > 0:\n"
            "            total = total + number\n"
            "    return total\n"
        ),
    },
    "unit_test_generation": {
        "task": "unit_test_generation",
        "input": (
            "def add(a: int, b: int) -> int:\n"
            "    return a + b\n"
        ),
    },
    "code_generation": {
        "task": "code_generation",
        "input": (
            "def is_palindrome(s: str) -> bool:\n"
            '    """Return True if s is a palindrome, ignoring case and '
            'non-alphanumeric characters."""\n'
        ),
    },
}

# The live path starts with the fast 1.5B model and ends with the 3B model.
# ``code_explanation`` is available on demand but is not in the default path:
# the 1.5B SFT output was too shallow to make a convincing live segment.
DEMO_ORDER = [
    "unit_test_generation",
    "code_refactoring",
    "code_generation",
]


class MemoryStatusEx(ctypes.Structure):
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


def free_ram_gb() -> float | None:
    """Return available physical RAM in GiB, or None if unsupported."""
    if os.name == "nt":
        status = MemoryStatusEx()
        status.dwLength = ctypes.sizeof(MemoryStatusEx)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullAvailPhys / (1024 ** 3)
        return None
    try:
        pages = os.sysconf("SC_AVPHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return pages * page_size / (1024 ** 3)
    except (AttributeError, ValueError, OSError):
        return None


def require_memory(min_free_gb: float, stage: str) -> None:
    free = free_ram_gb()
    if free is None:
        print(f"[warn] available RAM unknown at {stage}; continuing")
        return
    print(f"[mem] {stage}: {free:.2f} GiB free")
    if free < min_free_gb:
        raise RuntimeError(
            f"only {free:.2f} GiB free at {stage}; "
            f"refusing to load a model below {min_free_gb:.2f} GiB"
        )


def unload_model(model: str) -> None:
    """Best-effort unload; never fail the demo because stop is unavailable."""
    try:
        completed = subprocess.run(
            ["ollama", "stop", model],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if completed.returncode != 0:
            print(f"[warn] ollama stop {model}: {completed.stderr.strip()}")
        else:
            print(f"[ollama] unloaded {model}")
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"[warn] could not unload {model}: {exc}")


def run_one(
    task: str,
    model: str,
    *,
    host: str,
    num_ctx: int,
    num_thread: int,
    num_predict: int,
    timeout_s: int,
    record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    record = record or DEMO_RECORDS[task]
    messages = build_messages(record)
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "keep_alive": "30s",
        "options": {
            "temperature": 0.0,
            "top_p": 1.0,
            "repeat_penalty": 1.0,
            "num_ctx": num_ctx,
            "num_thread": num_thread,
            "num_predict": num_predict,
            "seed": 42,
        },
    }
    request = urllib.request.Request(
        host.rstrip("/") + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (TimeoutError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"{task} on {model} failed or timed out after {timeout_s}s: {exc}"
        ) from exc
    wall_s = time.perf_counter() - started

    message = data.get("message", {}).get("content", "")
    eval_count = data.get("eval_count")
    eval_duration_ns = data.get("eval_duration")
    tokens_per_s = None
    if eval_count and eval_duration_ns:
        tokens_per_s = eval_count / (eval_duration_ns / 1e9)

    return {
        "task": task,
        "model": model,
        "wall_s": round(wall_s, 2),
        "eval_count": eval_count,
        "tokens_per_s": round(tokens_per_s, 2) if tokens_per_s else None,
        "done_reason": data.get("done_reason"),
        "response": message,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--task",
        choices=sorted(DEMO_RECORDS),
        action="append",
        help=(
            "task to run; repeat for several tasks "
            "(default: unit tests, refactoring, code generation)"
        ),
    )
    parser.add_argument("--model", help="override the routing model for one task")
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--min-free-gb", type=float, default=3.0)
    parser.add_argument("--num-ctx", type=int, default=4096)
    parser.add_argument("--num-thread", type=int, default=2)
    parser.add_argument("--num-predict", type=int, default=160)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument(
        "--json-out",
        type=Path,
        help="optional path for a JSON record of the demo run",
    )
    args = parser.parse_args()

    tasks = args.task or DEMO_ORDER
    if args.model and len(tasks) != 1:
        parser.error("--model can only be used with one --task")
    if args.num_thread < 1 or args.num_thread > 4:
        parser.error("--num-thread must be between 1 and 4")
    if args.num_predict < 16:
        parser.error("--num-predict must be at least 16")

    print("SLM demo: safe CPU profile")
    print(
        f"context={args.num_ctx} threads={args.num_thread} "
        f"max_new_tokens={args.num_predict} timeout={args.timeout}s"
    )
    print("Output filter: on (regex review aid, not a sandbox).")
    print("This is a liveness/usability demo, not a benchmark.")
    print()

    results: list[dict[str, Any]] = []
    loaded_model: str | None = None
    try:
        for index, task in enumerate(tasks, 1):
            require_memory(args.min_free_gb, f"before {task}")
            model = args.model or ROUTING[task]
            if loaded_model and loaded_model != model:
                unload_model(loaded_model)
                loaded_model = None

            print(f"[{index}/{len(tasks)}] {task} -> {model}")
            result = run_one(
                task,
                model,
                host=args.host,
                num_ctx=args.num_ctx,
                num_thread=args.num_thread,
                num_predict=args.num_predict,
                timeout_s=args.timeout,
            )
            response_text = result["response"]
            filter_result = scan_text(response_text)
            result["filter"] = filter_result.as_dict()
            if not filter_result.allowed:
                result["response"] = "[redacted: output filter blocked]"
            results.append(result)
            loaded_model = model

            print(
                f"  wall={result['wall_s']}s "
                f"tokens={result['eval_count']} "
                f"tok/s={result['tokens_per_s']} "
                f"done={result['done_reason']}"
            )
            if filter_result.allowed:
                print("  --- response ---")
                print(response_text.strip())
            else:
                print("  --- response blocked by output filter ---")
                print(render_text(filter_result))
            print("  --- end response ---")
            print()
            require_memory(args.min_free_gb, f"after {task}")
    except RuntimeError as exc:
        print(f"\n[ABORT] {exc}")
        return 2
    finally:
        if loaded_model:
            unload_model(loaded_model)

    print("=== summary ===")
    for result in results:
        print(
            f"{result['task']}: {result['model']} | "
            f"{result['wall_s']}s | {result['eval_count']} tokens | "
            f"{result['tokens_per_s']} tok/s"
        )
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(results, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\nWrote {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
