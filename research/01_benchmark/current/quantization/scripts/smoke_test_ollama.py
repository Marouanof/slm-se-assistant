#!/usr/bin/env python3
"""Small Ollama smoke test for the SLM deployment models.

Uses only the standard library. It calls /api/chat with the benchmark decoding
parameters and prints the response plus timing information.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, help="Ollama model tag")
    parser.add_argument("--prompt", required=True, help="User prompt")
    parser.add_argument(
        "--system",
        default="You are a software engineering assistant. Follow the requested output format exactly.",
        help="System prompt",
    )
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--num-ctx", type=int, default=8192)
    parser.add_argument("--num-predict", type=int, default=512)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--top-p", type=float, default=1.0)
    parser.add_argument("--repeat-penalty", type=float, default=1.0)
    args = parser.parse_args()

    payload = {
        "model": args.model,
        "messages": [
            {"role": "system", "content": args.system},
            {"role": "user", "content": args.prompt},
        ],
        "stream": False,
        "options": {
            "temperature": args.temperature,
            "top_p": args.top_p,
            "repeat_penalty": args.repeat_penalty,
            "num_ctx": args.num_ctx,
            "num_predict": args.num_predict,
            "seed": 42,
        },
    }

    req = urllib.request.Request(
        args.host.rstrip("/") + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    started = time.perf_counter()
    with urllib.request.urlopen(req, timeout=900) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    wall_s = time.perf_counter() - started

    message = data.get("message", {}).get("content", "")
    eval_count = data.get("eval_count")
    eval_duration_ns = data.get("eval_duration")
    tokens_per_s = None
    if eval_count and eval_duration_ns:
        tokens_per_s = eval_count / (eval_duration_ns / 1e9)

    print("model:", args.model)
    print("wall_s:", round(wall_s, 2))
    print("eval_count:", eval_count)
    print("eval_duration_s:", round(eval_duration_ns / 1e9, 2) if eval_duration_ns else None)
    print("tokens_per_s:", round(tokens_per_s, 2) if tokens_per_s else None)
    print("done_reason:", data.get("done_reason"))
    print("--- response ---")
    print(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
