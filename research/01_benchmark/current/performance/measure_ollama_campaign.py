#!/usr/bin/env python3
"""Repeated Ollama campaign: p50/p95, peak RSS and compute cost.

This script reuses the guarded single-request profiler in
``measure_ollama_latency.py`` and adds:

- repeated runs per model/prompt, with p50/p95 TTFT and total wall time;
- peak Ollama process RSS sampled in a background thread (``psutil`` if
  available; otherwise only available system RAM is reported);
- minimum available system RAM during each request;
- a cold-versus-warm prompt-eval comparison as a KV-cache-reuse proxy;
- a compute-cost estimate per 1000 tasks at a user-supplied hourly rate.

It is a deployment profile, not a quality benchmark. It keeps the same safety
envelope as the demo: one request at a time, one model at a time, a free-RAM
abort guard and explicit model unload.

Examples:
    python measure_ollama_campaign.py --repeats 5
    python measure_ollama_campaign.py --repeats 3 --num-predict 64 `
        --hourly-rate 0.35 `
        --output-json campaign_profile.json --output-md campaign_profile.md
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from measure_ollama_latency import (
    DEFAULT_MODELS,
    PROMPTS,
    free_ram_gb,
    measure_one,
    require_memory,
    unload_model,
)

try:
    import psutil
except ImportError:  # pragma: no cover - optional dependency
    psutil = None


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 4)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return round(ordered[int(position)], 4)
    weight = position - lower
    return round(
        ordered[lower] + (ordered[upper] - ordered[lower]) * weight, 4
    )


def median_or_none(values: list[float]) -> float | None:
    return round(statistics.median(values), 4) if values else None


def find_ollama_server_pid(port: int = 11434) -> int | None:
    """Return the PID listening on the Ollama port, if psutil can see it."""
    if psutil is None:
        return None
    try:
        for connection in psutil.net_connections(kind="inet"):
            local = connection.laddr
            if (
                local
                and local.port == port
                and connection.status == psutil.CONN_LISTEN
                and connection.pid
            ):
                return int(connection.pid)
    except (psutil.AccessDenied, OSError):
        return None
    return None


def total_ram_gb() -> float | None:
    if psutil is not None:
        return round(psutil.virtual_memory().total / (1024 ** 3), 3)
    if os.name == "nt":
        return None
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return round(pages * page_size / (1024 ** 3), 3)
    except (AttributeError, ValueError, OSError):
        return None


class ResourceSampler(threading.Thread):
    """Sample available RAM and Ollama RSS while one request is running."""

    def __init__(self, interval_s: float = 0.25) -> None:
        super().__init__(daemon=True)
        self.interval_s = interval_s
        self.stop_event = threading.Event()
        self.min_available_gb: float | None = None
        self.peak_ollama_rss_gb: float | None = None
        self._total_ram_gb = total_ram_gb()
        self.server_pid = find_ollama_server_pid()
        self.rss_method = "server_process_tree" if self.server_pid else "name_filter"

    def _server_tree_rss_gb(self) -> float | None:
        if psutil is None or not self.server_pid:
            return None
        try:
            root = psutil.Process(self.server_pid)
            processes = [root] + root.children(recursive=True)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None
        total = 0
        for process in processes:
            try:
                total += int(process.memory_info().rss)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return round(total / (1024 ** 3), 3)

    def _name_filter_rss_gb(self) -> float | None:
        if psutil is None:
            return None
        total = 0
        for process in psutil.process_iter(["name", "memory_info"]):
            try:
                name = (process.info.get("name") or "").lower()
                if "ollama" not in name:
                    continue
                memory = process.info.get("memory_info")
                if memory is not None:
                    total += int(memory.rss)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return round(total / (1024 ** 3), 3)

    def _ollama_rss_gb(self) -> float | None:
        tree = self._server_tree_rss_gb()
        if tree is not None:
            return tree
        return self._name_filter_rss_gb()

    def run(self) -> None:
        while not self.stop_event.is_set():
            free = free_ram_gb()
            if free is not None:
                if self.min_available_gb is None or free < self.min_available_gb:
                    self.min_available_gb = free
            rss = self._ollama_rss_gb()
            if rss is not None:
                if self.peak_ollama_rss_gb is None or rss > self.peak_ollama_rss_gb:
                    self.peak_ollama_rss_gb = rss
            self.stop_event.wait(self.interval_s)

    def stop(self) -> None:
        self.stop_event.set()
        self.join(timeout=2)


def summarize_group(runs: list[dict[str, Any]], hourly_rate: float) -> dict[str, Any]:
    ok = [run for run in runs if run.get("status") == "ok"]
    errors = len(runs) - len(ok)
    ttft = [float(run["ttft_s"]) for run in ok if run.get("ttft_s") is not None]
    total = [float(run["total_wall_s"]) for run in ok]
    tok_s = [
        float(run["ollama_tokens_per_s"])
        for run in ok
        if run.get("ollama_tokens_per_s") is not None
    ]
    prompt_eval = [
        float(run["prompt_eval_s"])
        for run in ok
        if run.get("prompt_eval_s") is not None
    ]
    eval_s = [
        float(run["eval_s"]) for run in ok if run.get("eval_s") is not None
    ]
    output_tokens = [
        int(run["output_tokens"])
        for run in ok
        if run.get("output_tokens") is not None
    ]
    free_min = [
        float(run["free_gb_min"])
        for run in ok
        if run.get("free_gb_min") is not None
    ]
    rss_peak = [
        float(run["peak_ollama_rss_gb"])
        for run in ok
        if run.get("peak_ollama_rss_gb") is not None
    ]

    total_p50 = median_or_none(total)
    cold_prompt_eval = (
        float(ok[0]["prompt_eval_s"])
        if ok and ok[0].get("prompt_eval_s") is not None
        else None
    )
    warm_prompt_eval = [
        float(run["prompt_eval_s"])
        for run in ok[1:]
        if run.get("prompt_eval_s") is not None
    ]
    warm_prompt_eval_p50 = median_or_none(warm_prompt_eval)
    speedup = None
    if cold_prompt_eval and warm_prompt_eval_p50 and warm_prompt_eval_p50 > 0:
        speedup = round(cold_prompt_eval / warm_prompt_eval_p50, 3)

    return {
        "n": len(runs),
        "ok": len(ok),
        "errors": errors,
        "ttft_p50_s": percentile(ttft, 0.50),
        "ttft_p95_s": percentile(ttft, 0.95),
        "total_p50_s": total_p50,
        "total_p95_s": percentile(total, 0.95),
        "tokens_per_s_p50": median_or_none(tok_s),
        "prompt_eval_p50_s": median_or_none(prompt_eval),
        "eval_p50_s": median_or_none(eval_s),
        "output_tokens_mean": median_or_none(
            [float(value) for value in output_tokens]
        ),
        "free_gb_min": round(min(free_min), 3) if free_min else None,
        "peak_ollama_rss_gb": round(max(rss_peak), 3) if rss_peak else None,
        "cold_prompt_eval_s": cold_prompt_eval,
        "warm_prompt_eval_p50_s": warm_prompt_eval_p50,
        "kv_cache_prompt_eval_speedup": speedup,
        "compute_seconds_per_1k_tasks": round(total_p50 * 1000, 1)
        if total_p50 is not None
        else None,
        "cost_per_1k_tasks_usd": round(total_p50 / 3600 * hourly_rate * 1000, 4)
        if total_p50 is not None and hourly_rate > 0
        else None,
    }


def summarize(
    runs: list[dict[str, Any]], hourly_rate: float
) -> dict[str, Any]:
    by_model_prompt: dict[str, dict[str, Any]] = {}
    by_model: dict[str, Any] = {}
    for run in runs:
        model = str(run["model"])
        prompt_id = str(run["prompt_id"])
        by_model_prompt.setdefault(model, {}).setdefault(prompt_id, []).append(run)
        by_model.setdefault(model, []).append(run)

    prompt_summary = {
        model: {
            prompt_id: summarize_group(group, hourly_rate)
            for prompt_id, group in prompts.items()
        }
        for model, prompts in by_model_prompt.items()
    }
    model_summary = {
        model: summarize_group(group, hourly_rate)
        for model, group in by_model.items()
    }
    return {
        "by_model_prompt": prompt_summary,
        "by_model": model_summary,
    }


def pct_or_dash(value: Any) -> str:
    return "—" if value is None else f"{value:.2f}"


def build_markdown(
    metadata: dict[str, Any], summary: dict[str, Any]
) -> str:
    lines: list[str] = []
    lines.append("# Repeated Ollama campaign — p50/p95, RSS and cost")
    lines.append("")
    lines.append(
        "**Status:** local CPU deployment profile, not a quality benchmark. "
        "Single machine, sequential requests, one model at a time."
    )
    lines.append("")
    lines.append("## Method")
    lines.append("")
    lines.append(
        f"- Date: {metadata['started_utc']} (UTC)."
    )
    lines.append(
        f"- Models: {', '.join(f'`{model}`' for model in metadata['models'])}."
    )
    lines.append(
        f"- Prompts: {', '.join(f'`{prompt}`' for prompt in metadata['prompts'])}."
    )
    lines.append(
        f"- Repeats: {metadata['repeats']}; `num_ctx={metadata['num_ctx']}`, "
        f"`num_thread={metadata['num_thread']}`, "
        f"`num_predict={metadata['num_predict']}`."
    )
    lines.append(
        "- Streaming `/api/chat`; TTFT is the first non-empty content chunk."
    )
    lines.append(
        "- One request at a time, one model at a time; free-RAM guard and "
        "explicit unload."
    )
    if psutil is None:
        lines.append(
            "- `psutil` is unavailable, so peak process RSS is not reported; "
            "only available system RAM is recorded."
        )
    elif metadata.get("rss_method") == "server_process_tree":
        lines.append(
            "- Peak RSS is the Ollama server process and its children, sampled "
            "every 0.25 s."
        )
    else:
        lines.append(
            "- Peak RSS is the sum of processes whose name contains `ollama`, "
            "sampled every 0.25 s (server PID not found)."
        )
    lines.append(
        f"- Cost is compute time at a configurable rate of "
        f"`{metadata['hourly_rate_usd']} USD/hour`; it is not an energy measurement."
    )
    lines.append("")
    lines.append("## Per model and prompt")
    lines.append("")
    lines.append(
        "| Model | Prompt | n | TTFT p50 | TTFT p95 | Total p50 | Total p95 | tok/s p50 | Out tokens | Prompt eval p50 | Free RAM min | Peak Ollama RSS | Cost / 1k tasks |"
    )
    lines.append(
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    for model, prompts in summary["by_model_prompt"].items():
        for prompt_id, item in prompts.items():
            lines.append(
                "| `{}` | `{}` | {} | {} s | {} s | {} s | {} s | {} | {} | {} s | {} GiB | {} GiB | {} |".format(
                    model,
                    prompt_id,
                    item["n"],
                    pct_or_dash(item["ttft_p50_s"]),
                    pct_or_dash(item["ttft_p95_s"]),
                    pct_or_dash(item["total_p50_s"]),
                    pct_or_dash(item["total_p95_s"]),
                    pct_or_dash(item["tokens_per_s_p50"]),
                    pct_or_dash(item["output_tokens_mean"]),
                    pct_or_dash(item["prompt_eval_p50_s"]),
                    pct_or_dash(item["free_gb_min"]),
                    pct_or_dash(item["peak_ollama_rss_gb"]),
                    "—"
                    if item["cost_per_1k_tasks_usd"] is None
                    else f"${item['cost_per_1k_tasks_usd']:.4f}",
                )
            )
    lines.append("")
    lines.append("## Per model")
    lines.append("")
    lines.append(
        "| Model | n | TTFT p50 | TTFT p95 | Total p50 | Total p95 | tok/s p50 | Free RAM min | Peak Ollama RSS | Cost / 1k tasks |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for model, item in summary["by_model"].items():
        lines.append(
            "| `{}` | {} | {} s | {} s | {} s | {} s | {} | {} GiB | {} GiB | {} |".format(
                model,
                item["n"],
                pct_or_dash(item["ttft_p50_s"]),
                pct_or_dash(item["ttft_p95_s"]),
                pct_or_dash(item["total_p50_s"]),
                pct_or_dash(item["total_p95_s"]),
                pct_or_dash(item["tokens_per_s_p50"]),
                pct_or_dash(item["free_gb_min"]),
                pct_or_dash(item["peak_ollama_rss_gb"]),
                "—"
                if item["cost_per_1k_tasks_usd"] is None
                else f"${item['cost_per_1k_tasks_usd']:.4f}",
            )
        )
    lines.append("")
    lines.append("## KV-cache proxy")
    lines.append("")
    lines.append(
        "The first run of a model/prompt is cold; the following runs are warm. "
        "A cold/warm prompt-eval speedup above 1 suggests prompt-prefix cache "
        "reuse. This is a proxy, not a controlled KV-cache benchmark."
    )
    lines.append("")
    lines.append("| Model | Prompt | Cold prompt eval | Warm prompt eval p50 | Speedup |")
    lines.append("|---|---|---:|---:|---:|")
    for model, prompts in summary["by_model_prompt"].items():
        for prompt_id, item in prompts.items():
            lines.append(
                "| `{}` | `{}` | {} s | {} s | {}× |".format(
                    model,
                    prompt_id,
                    pct_or_dash(item["cold_prompt_eval_s"]),
                    pct_or_dash(item["warm_prompt_eval_p50_s"]),
                    pct_or_dash(item["kv_cache_prompt_eval_speedup"]),
                )
            )
    lines.append("")
    lines.append("## Limitations")
    lines.append("")
    lines.append(
        "- Single laptop, sequential requests; no batching or concurrent serving."
    )
    lines.append(
        "- Peak RSS is the Ollama server process tree, not the full system "
        "commit charge or page-file pressure; memory-mapped weights may be "
        "undercounted."
    )
    lines.append(
        "- Cost is compute time at a chosen rate, not energy or cloud billing."
    )
    lines.append(
        "- The prompts are synthetic and short; they are for deployment planning, "
        "not for estimating benchmark latency."
    )
    lines.append(
        "- Cold TTFT includes model load; use `prompt_eval_p50_s` for the "
        "prompt-processing component."
    )
    lines.append("")
    return "\n".join(lines)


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
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--min-free-gb", type=float, default=3.0)
    parser.add_argument("--num-ctx", type=int, default=4096)
    parser.add_argument("--num-thread", type=int, default=2)
    parser.add_argument("--num-predict", type=int, default=128)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument(
        "--hourly-rate",
        type=float,
        default=0.0,
        help="compute price in USD per hour for the cost estimate (0 disables it)",
    )
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args()

    models = args.model or DEFAULT_MODELS
    prompt_ids = args.prompt or sorted(PROMPTS)
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.num_thread < 1 or args.num_thread > 4:
        parser.error("--num-thread must be between 1 and 4")
    if args.num_predict < 16:
        parser.error("--num-predict must be at least 16")
    if args.hourly_rate < 0:
        parser.error("--hourly-rate must be non-negative")

    server_pid = find_ollama_server_pid()
    metadata = {
        "started_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "host": args.host,
        "models": models,
        "prompts": prompt_ids,
        "repeats": args.repeats,
        "num_ctx": args.num_ctx,
        "num_thread": args.num_thread,
        "num_predict": args.num_predict,
        "timeout_s": args.timeout,
        "min_free_gb": args.min_free_gb,
        "hourly_rate_usd": args.hourly_rate,
        "psutil_available": psutil is not None,
        "ollama_server_pid": server_pid,
        "rss_method": "server_process_tree" if server_pid else "name_filter",
        "total_ram_gb": total_ram_gb(),
    }

    print("Ollama repeated campaign: safe CPU settings")
    print(
        f"models={len(models)} prompts={len(prompt_ids)} repeats={args.repeats} "
        f"context={args.num_ctx} threads={args.num_thread} "
        f"max_new_tokens={args.num_predict} timeout={args.timeout}s"
    )
    if psutil is None:
        print("Peak RSS sampling: unavailable (RAM only)")
    elif server_pid:
        print(f"Peak RSS sampling: psutil server tree (PID {server_pid})")
    else:
        print("Peak RSS sampling: psutil name filter (server PID not found)")
    print()

    runs: list[dict[str, Any]] = []
    loaded_model: str | None = None
    try:
        for model in models:
            if loaded_model and loaded_model != model:
                unload_model(loaded_model)
                loaded_model = None
            for prompt_id in prompt_ids:
                for repeat in range(1, args.repeats + 1):
                    require_memory(
                        args.min_free_gb, f"before {model}/{prompt_id}/{repeat}"
                    )
                    print(f"[run] {model} | {prompt_id} | repeat {repeat}")
                    sampler = ResourceSampler()
                    sampler.start()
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
                    sampler.stop()
                    result["free_gb_min"] = (
                        round(sampler.min_available_gb, 3)
                        if sampler.min_available_gb is not None
                        else None
                    )
                    result["peak_ollama_rss_gb"] = sampler.peak_ollama_rss_gb
                    result["total_ram_gb"] = sampler._total_ram_gb
                    runs.append(result)
                    loaded_model = model
                    if result["status"] != "ok":
                        print(f"  ERROR: {result['error']}")
                    else:
                        print(
                            f"  ttft={result['ttft_s']}s "
                            f"total={result['total_wall_s']}s "
                            f"tok/s={result['ollama_tokens_per_s']} "
                            f"prompt_eval={result['prompt_eval_s']}s "
                            f"out={result['output_tokens']} "
                            f"free_min={result['free_gb_min']} GiB "
                            f"rss_peak={result['peak_ollama_rss_gb']} GiB "
                            f"done={result['done_reason']}"
                        )
                    require_memory(
                        args.min_free_gb, f"after {model}/{prompt_id}/{repeat}"
                    )
            print()
    except RuntimeError as exc:
        print(f"\n[ABORT] {exc}")
        return 2
    finally:
        if loaded_model:
            unload_model(loaded_model)

    summary = summarize(runs, args.hourly_rate)
    payload = {
        "metadata": metadata,
        "runs": runs,
        "summary": summary,
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"\nWrote {args.output_json}")

    if args.output_md:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(
            build_markdown(metadata, summary) + "\n", encoding="utf-8"
        )
        print(f"Wrote {args.output_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
