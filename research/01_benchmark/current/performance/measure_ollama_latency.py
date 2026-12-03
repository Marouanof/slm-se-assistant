#!/usr/bin/env python3
"""Measure Ollama TTFT, throughput and memory on the CPU-only laptop.

This is a deployment profile, not a benchmark. It sends short public prompts to
the two routed Q4_K_M models with streaming enabled, so the first content chunk
gives a wall-clock TTFT. The script keeps the same safety envelope as the demo:

- one request at a time, one model at a time;
- ``num_ctx=4096``, ``num_thread=2``, bounded ``num_predict``;
- request timeout, free-RAM abort guard and explicit model unload;
- no raw generated output is written; only metrics and a response digest.

Examples:
    python measure_ollama_latency.py
    python measure_ollama_latency.py --repeats 2
    python measure_ollama_latency.py --model slm-qwen15-sft-v3:q4_k_m
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_MODELS = [
    "slm-qwen15-sft-v3:q4_k_m",
    "slm-qwen3-base:q4_k_m",
]

PROMPTS: dict[str, str] = {
    "short": "Write a Python function that returns the sum of two integers.",
    "medium": (
        "Write a Python function that returns the sum of all even numbers in a "
        "list of integers. Include a short docstring and a type hint."
    ),
}

SYSTEM_PROMPT = (
    "You are a software engineering assistant. Follow the requested output "
    "format exactly."
)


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
    try:
        completed = subprocess.run(
            ["ollama", "stop", model],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if completed.returncode == 0:
            print(f"[ollama] unloaded {model}")
        else:
            print(f"[warn] ollama stop {model}: {completed.stderr.strip()}")
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"[warn] could not unload {model}: {exc}")


def as_seconds(value: Any) -> float | None:
    if value is None:
        return None
    return round(float(value) / 1e9, 6)


def measure_one(
    model: str,
    prompt_id: str,
    prompt: str,
    *,
    host: str,
    num_ctx: int,
    num_thread: int,
    num_predict: int,
    timeout_s: int,
    repeat: int,
) -> dict[str, Any]:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "stream": True,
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

    free_before = free_ram_gb()
    started = time.perf_counter()
    first_content_at: float | None = None
    content: list[str] = []
    final: dict[str, Any] = {}

    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            for raw_line in response:
                line = raw_line.strip()
                if not line:
                    continue
                chunk = json.loads(line)
                message = chunk.get("message") or {}
                text = message.get("content") or ""
                if text:
                    if first_content_at is None:
                        first_content_at = time.perf_counter()
                    content.append(text)
                if chunk.get("done"):
                    final = chunk
                    break
    except (TimeoutError, urllib.error.URLError, json.JSONDecodeError) as exc:
        return {
            "status": "error",
            "model": model,
            "prompt_id": prompt_id,
            "repeat": repeat,
            "error": str(exc),
            "free_gb_before": round(free_before, 3) if free_before is not None else None,
        }

    finished = time.perf_counter()
    total_s = finished - started
    ttft_s = (first_content_at - started) if first_content_at else None
    response_text = "".join(content)
    eval_count = final.get("eval_count")
    eval_duration = final.get("eval_duration")
    tokens_per_s = None
    if eval_count and eval_duration:
        tokens_per_s = float(eval_count) / (float(eval_duration) / 1e9)
    end_to_end_tokens_per_s = (float(eval_count) / total_s) if eval_count else None

    free_after = free_ram_gb()
    return {
        "status": "ok",
        "model": model,
        "prompt_id": prompt_id,
        "repeat": repeat,
        "ttft_s": round(ttft_s, 4) if ttft_s is not None else None,
        "total_wall_s": round(total_s, 4),
        "load_s": as_seconds(final.get("load_duration")),
        "prompt_eval_s": as_seconds(final.get("prompt_eval_duration")),
        "eval_s": as_seconds(final.get("eval_duration")),
        "prompt_tokens": final.get("prompt_eval_count"),
        "output_tokens": eval_count,
        "ollama_tokens_per_s": round(tokens_per_s, 4) if tokens_per_s else None,
        "end_to_end_tokens_per_s": (
            round(end_to_end_tokens_per_s, 4)
            if end_to_end_tokens_per_s
            else None
        ),
        "done_reason": final.get("done_reason"),
        "response_chars": len(response_text),
        "response_sha256": hashlib.sha256(response_text.encode("utf-8")).hexdigest(),
        "free_gb_before": round(free_before, 3) if free_before is not None else None,
        "free_gb_after": round(free_after, 3) if free_after is not None else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model",
        action="append",
        choices=DEFAULT_MODELS,
        help="model to measure; repeatable (default: both routed models)",
    )
    parser.add_argument(
        "--prompt",
        action="append",
        choices=sorted(PROMPTS),
        help="prompt id to measure; repeatable (default: both)",
    )
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--min-free-gb", type=float, default=3.0)
    parser.add_argument("--num-ctx", type=int, default=4096)
    parser.add_argument("--num-thread", type=int, default=2)
    parser.add_argument("--num-predict", type=int, default=128)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--json-out", type=Path, help="write aggregate JSON here")
    args = parser.parse_args()

    models = args.model or DEFAULT_MODELS
    prompt_ids = args.prompt or sorted(PROMPTS)
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.num_thread < 1 or args.num_thread > 4:
        parser.error("--num-thread must be between 1 and 4")
    if args.num_predict < 16:
        parser.error("--num-predict must be at least 16")

    print("Ollama latency profile: safe CPU settings")
    print(
        f"models={len(models)} prompts={len(prompt_ids)} repeats={args.repeats} "
        f"context={args.num_ctx} threads={args.num_thread} "
        f"max_new_tokens={args.num_predict} timeout={args.timeout}s"
    )
    print("Streaming is enabled to measure TTFT; this is not a quality benchmark.")
    print()

    results: list[dict[str, Any]] = []
    loaded_model: str | None = None
    try:
        for model in models:
            if loaded_model and loaded_model != model:
                unload_model(loaded_model)
                loaded_model = None
            for prompt_id in prompt_ids:
                for repeat in range(1, args.repeats + 1):
                    require_memory(args.min_free_gb, f"before {model}/{prompt_id}/{repeat}")
                    print(f"[run] {model} | {prompt_id} | repeat {repeat}")
                    result = measure_one(
                        model,
                        prompt_id,
                        PROMPTS[prompt_id],
                        host=args.host,
                        num_ctx=args.num_ctx,
                        num_thread=args.num_thread,
                        num_predict=args.num_predict,
                        timeout_s=args.timeout,
                        repeat=repeat,
                    )
                    results.append(result)
                    loaded_model = model
                    if result["status"] != "ok":
                        print(f"  ERROR: {result['error']}")
                    else:
                        print(
                            f"  ttft={result['ttft_s']}s "
                            f"total={result['total_wall_s']}s "
                            f"tok/s={result['ollama_tokens_per_s']} "
                            f"load={result['load_s']}s "
                            f"prompt_tokens={result['prompt_tokens']} "
                            f"output_tokens={result['output_tokens']} "
                            f"done={result['done_reason']} "
                            f"free={result['free_gb_after']} GiB"
                        )
                    require_memory(args.min_free_gb, f"after {model}/{prompt_id}/{repeat}")
            print()
    except RuntimeError as exc:
        print(f"\n[ABORT] {exc}")
        return 2
    finally:
        if loaded_model:
            unload_model(loaded_model)

    print("=== summary ===")
    for result in results:
        if result["status"] == "ok":
            print(
                f"{result['model']} | {result['prompt_id']} | "
                f"TTFT {result['ttft_s']}s | total {result['total_wall_s']}s | "
                f"{result['ollama_tokens_per_s']} tok/s | "
                f"{result['output_tokens']} tokens"
            )
        else:
            print(f"{result['model']} | {result['prompt_id']} | ERROR")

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
