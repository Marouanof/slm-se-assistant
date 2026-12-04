#!/usr/bin/env python3
"""Contract tests for the frozen app <-> mock-llm boundary (docs/contract.md).

Runs against a live `mock-llm` (docker compose publishes it on :8001). Uses only
the standard library so it runs anywhere `python`/`python3` does — no extra deps.
Exits non-zero if any assertion fails, so it is safe to gate a commit on.

    python3 scripts/contract_test.py
    LLM_BASE_URL=http://localhost:8001 python3 scripts/contract_test.py
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("LLM_BASE_URL", "http://localhost:8001").rstrip("/")

_checks = 0
_failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    global _checks
    _checks += 1
    print(f"[{'PASS' if condition else 'FAIL'}] {label}" + (f"  ({detail})" if not condition and detail else ""))
    if not condition:
        _failures.append(label)


def _get_json(path: str, timeout: float = 5.0) -> tuple[int, object]:
    try:
        with urllib.request.urlopen(BASE + path, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def _post_json(path: str, body: dict, timeout: float = 10.0) -> tuple[int, object]:
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def _sse_frames(path: str, body: dict | None = None, max_frames: int = 500, timeout: float = 45.0) -> list[dict]:
    """Read an SSE stream until `[DONE]` (or max_frames); return parsed data frames."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method="POST" if body else "GET")
    frames: list[dict] = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode(errors="replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[len("data:"):].strip()
            if payload == "[DONE]":
                break
            try:
                frames.append(json.loads(payload))
            except json.JSONDecodeError:
                frames.append({"__raw__": payload})
            if len(frames) >= max_frames:
                break
    return frames


def _has_keys(obj: object, keys: tuple[str, ...]) -> bool:
    return isinstance(obj, dict) and all(k in obj for k in keys)


def check_models() -> None:
    status, body = _get_json("/v1/models")
    check("GET /v1/models -> 200 {models:[...]}", status == 200 and _has_keys(body, ("models",)))
    models = body.get("models", []) if isinstance(body, dict) else []
    check("GET /v1/models -> model entries carry id/ready/quant/ctx",
          bool(models) and all(_has_keys(m, ("id", "ready", "quant", "ctx")) for m in models))


def check_gpu() -> None:
    status, body = _get_json("/v1/gpu/stats")
    keys = ("vramUsed", "vramTotal", "utilPct", "tempC", "powerW", "ts")
    check("GET /v1/gpu/stats -> 200 with full telemetry shape", status == 200 and _has_keys(body, keys))


def check_jobs() -> None:
    status, body = _get_json("/v1/jobs")
    check("GET /v1/jobs -> 200 {jobs:[...]}", status == 200 and _has_keys(body, ("jobs",)))
    jobs = body.get("jobs", []) if isinstance(body, dict) else []
    keys = ("id", "name", "baseModel", "method", "status", "progress", "config", "createdAt")
    check("GET /v1/jobs -> job entries carry the documented fields",
          bool(jobs) and all(_has_keys(j, keys) for j in jobs))

    frames = _sse_frames("/v1/jobs/job-001/loss", max_frames=1, timeout=15.0)
    check("GET /v1/jobs/:id/loss -> SSE {step,loss} frames", bool(frames) and _has_keys(frames[0], ("step", "loss")))


def check_chat() -> None:
    frames = _sse_frames(
        "/v1/chat/completions",
        {"model": "qwen-7b-lora", "messages": [{"role": "user", "content": "hello"}], "stream": True},
    )
    deltas = [f for f in frames if "choices" in f]
    usage = [f for f in frames if "usage" in f]
    check("POST /v1/chat/completions -> streams delta frames", bool(deltas))
    check("POST /v1/chat/completions -> delta shape choices[].delta.content",
          bool(deltas) and all(_has_keys(f["choices"][0], ("delta",)) and "content" in f["choices"][0]["delta"]
                               for f in deltas if isinstance(f.get("choices"), list) and f["choices"]))
    check("POST /v1/chat/completions -> single usage frame", len(usage) == 1)
    check("POST /v1/chat/completions -> usage carries tokens/latency/ttft",
          len(usage) == 1 and _has_keys(usage[0]["usage"],
                                       ("prompt_tokens", "completion_tokens", "latency_ms", "ttft_ms")))


def check_errors() -> None:
    expected = {
        "MODEL_OVERLOADED": 503,
        "MODEL_NOT_READY": 503,
        "CONTEXT_EXCEEDED": 413,
        "RATE_LIMITED": 429,
        "SANDBOX_FAILED": 502,
        "INTERNAL": 500,
    }
    for code, want_status in expected.items():
        status, body = _post_json(f"/v1/chat/completions?fail={code}", {"messages": [{"role": "user", "content": "x"}]})
        ok = status == want_status and _has_keys(body, ("error",)) and body["error"].get("code") == code
        check(f"?fail={code} -> {want_status} {{error.code:{code}}}", ok, f"got {status} {body}")
    status, body = _post_json("/v1/chat/completions?fail=MODEL_OVERLOADED", {"messages": []})
    check("?fail=MODEL_OVERLOADED -> error.retryAfterMs present",
          _has_keys(body, ("error",)) and "retryAfterMs" in body["error"])


def check_static() -> None:
    status, body = _get_json("/api/models/benchmark")
    check("GET /api/models/benchmark -> run/dataset/tasks/models shape",
          status == 200 and _has_keys(body, ("lastRun", "dataset", "tasks", "models")))
    models = body.get("models", []) if isinstance(body, dict) else []
    keys = ("name", "params", "code", "tests", "bugs", "latencyMs", "vramGB", "costPerTask", "best")
    check("GET /api/models/benchmark -> model rows carry the documented metrics",
          bool(models) and all(_has_keys(m, keys) for m in models))

    status, body = _get_json("/api/evaluation/runs")
    check("GET /api/evaluation/runs -> {runs:[...]}", status == 200 and _has_keys(body, ("runs",)))
    runs = body.get("runs", []) if isinstance(body, dict) else []
    check("GET /api/evaluation/runs -> run rows carry metrics/ablations/createdAt",
          bool(runs) and all(_has_keys(r, ("id", "model", "dataset", "metrics", "ablations", "createdAt"))
                             for r in runs))


def main() -> int:
    print(f"== contract test against {BASE} (docs/contract.md) ==")
    try:
        check_models()
        check_gpu()
        check_jobs()
        check_chat()
        check_errors()
        check_static()
    except urllib.error.URLError as exc:
        print(f"[FAIL] cannot reach mock-llm at {BASE}: {exc}")
        print("\nECONTRACT: mock-llm is not running (start it with `make up`).")
        return 1

    print(f"\n{_checks - len(_failures)}/{_checks} contract assertions passed")
    if _failures:
        print("FAILED: " + "; ".join(_failures))
        return 1
    print("CONTRACT OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
