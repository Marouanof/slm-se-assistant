#!/usr/bin/env python3
"""Reference client for integrating the SLM into the team application.

This is the smallest useful adapter around the measured deployment profile:

- route each task to the Q4_K_M model selected by the benchmark;
- build the canonical prompt messages for that task;
- call Ollama ``/api/chat`` with the conservative CPU options;
- apply the regex output filter and redact blocked responses;
- return a JSON-serializable record.

It is deliberately not a web server, a queue or a benchmark. The application
owns concurrency, retries and the final UI. Keep requests sequential and one
model resident at a time on the target laptop.

Examples:
    python integration_client.py --task code_generation `
      --prompt "def add(a, b):"

    python integration_client.py --task unit_test_generation `
      --prompt-file "$env:TEMP\\function.py" --json-out "$env:TEMP\\result.json"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

DEMO_DIR = Path(__file__).resolve().parent
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))

from output_filter import scan_text  # noqa: E402
from run_demo import require_memory, run_one  # noqa: E402

# Full six-task deployment routing. The interactive demo deliberately runs only
# four tasks for time; the application can use all six.
ROUTING = {
    "code_generation": "slm-qwen3-base:q4_k_m",
    "bug_detection": "slm-qwen3-base:q4_k_m",
    "code_completion": "slm-qwen3-base:q4_k_m",
    "code_refactoring": "slm-qwen15-sft-v3:q4_k_m",
    "code_explanation": "slm-qwen15-sft-v3:q4_k_m",
    "unit_test_generation": "slm-qwen15-sft-v3:q4_k_m",
}


def generate(
    task: str,
    prompt: str | None = None,
    *,
    host: str = "http://localhost:11434",
    num_ctx: int = 8192,
    num_thread: int = 2,
    num_predict: int = 512,
    timeout_s: int = 180,
    min_free_gb: float = 3.0,
    record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate one response for ``task`` and apply the output filter.

    ``prompt`` is wrapped by the canonical task template. If the caller already
    has a record with ``task`` and ``input``, pass it as ``record`` instead.
    The caller is responsible for unloading models and for keeping requests
    sequential.
    """
    if task not in ROUTING:
        raise KeyError(f"Unknown task: {task}")
    if record is None:
        if prompt is None:
            raise ValueError("prompt or record is required")
        record = {"task": task, "input": prompt}

    require_memory(min_free_gb, f"before {task}")
    result = run_one(
        task,
        ROUTING[task],
        host=host,
        num_ctx=num_ctx,
        num_thread=num_thread,
        num_predict=num_predict,
        timeout_s=timeout_s,
        record=record,
    )

    filter_result = scan_text(result["response"])
    filter_data = filter_result.as_dict()
    # The excerpt can contain the dangerous text that triggered the rule.
    # Keep the rule/line metadata, but never return the excerpt to the app.
    for flag in filter_data.get("flags", []):
        flag["excerpt"] = "[redacted]"
    result["filter"] = filter_data
    if not filter_result.allowed:
        result["response"] = "[redacted: output filter blocked]"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True, choices=sorted(ROUTING))
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--prompt", help="task input text")
    source.add_argument("--prompt-file", type=Path, help="read the task input from a file")
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--num-ctx", type=int, default=8192)
    parser.add_argument("--num-thread", type=int, default=2)
    parser.add_argument("--num-predict", type=int, default=512)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--min-free-gb", type=float, default=3.0)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()

    prompt = args.prompt
    if args.prompt_file is not None:
        prompt = args.prompt_file.read_text(encoding="utf-8")
    if not prompt or not prompt.strip():
        parser.error("the prompt is empty")

    try:
        result = generate(
            args.task,
            prompt,
            host=args.host,
            num_ctx=args.num_ctx,
            num_thread=args.num_thread,
            num_predict=args.num_predict,
            timeout_s=args.timeout,
            min_free_gb=args.min_free_gb,
        )
    except (KeyError, ValueError, RuntimeError) as exc:
        print(f"[ABORT] {exc}")
        return 2

    print(
        f"{result['task']} -> {result['model']} | "
        f"{result['wall_s']}s | {result['eval_count']} tokens | "
        f"{result['tokens_per_s']} tok/s | done={result['done_reason']}"
    )
    print("Output filter: on (regex review aid, not a sandbox).")
    print("--- response ---")
    print(result["response"].strip())
    print("--- end response ---")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
