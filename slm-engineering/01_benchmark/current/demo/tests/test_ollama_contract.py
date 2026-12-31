#!/usr/bin/env python3
r"""Contract tests for the demo's Ollama HTTP request/response shape.

These tests use a local mock HTTP server. They do not need Ollama, a model, a
GPU or network access, and they never execute generated code.

Run from the repository root:
    python -m unittest discover -s slm-engineering\01_benchmark\current\demo\tests -v
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from unittest.mock import patch

DEMO_DIR = Path(__file__).resolve().parents[1]
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))

import run_demo  # noqa: E402

DEFAULT_RESPONSE: dict[str, Any] = {
    "message": {
        "role": "assistant",
        "content": "def test_add():\n    assert add(1, 2) == 3\n",
    },
    "eval_count": 42,
    "eval_duration": 1_000_000_000,
    "done_reason": "stop",
}


class MockOllama:
    """Tiny threaded HTTP server that mimics one Ollama /api/chat response."""

    def __init__(
        self,
        response: dict[str, Any] | None = None,
        *,
        status: int = 200,
        body: bytes | None = None,
        delay_s: float = 0.0,
    ) -> None:
        self.response = response if response is not None else DEFAULT_RESPONSE
        self.status = status
        self.body = body
        self.delay_s = delay_s
        self.requests: list[dict[str, Any]] = []
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    payload = None
                owner.requests.append(
                    {
                        "path": self.path,
                        "headers": {key.lower(): value for key, value in self.headers.items()},
                        "payload": payload,
                    }
                )
                if owner.delay_s:
                    time.sleep(owner.delay_s)
                body = (
                    owner.body
                    if owner.body is not None
                    else json.dumps(owner.response).encode("utf-8")
                )
                try:
                    self.send_response(owner.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

            def log_message(self, format: str, *args: Any) -> None:
                return

        return Handler

    def __enter__(self) -> "MockOllama":
        self._thread.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)

    @property
    def host(self) -> str:
        host, port = self._server.server_address
        return f"http://{host}:{port}"


class OllamaContractTests(unittest.TestCase):
    def test_request_and_response_contract(self) -> None:
        with MockOllama() as mock:
            result = run_demo.run_one(
                "unit_test_generation",
                "slm-qwen15-sft-v3:q4_k_m",
                host=mock.host,
                num_ctx=4096,
                num_thread=2,
                num_predict=160,
                timeout_s=5,
            )

        self.assertEqual(len(mock.requests), 1)
        request = mock.requests[0]
        self.assertEqual(request["path"], "/api/chat")
        self.assertEqual(request["headers"]["content-type"], "application/json")
        self.assertGreater(int(request["headers"]["content-length"]), 0)

        payload = request["payload"]
        self.assertEqual(payload["model"], "slm-qwen15-sft-v3:q4_k_m")
        self.assertEqual(payload["messages"], run_demo.build_messages(run_demo.DEMO_RECORDS["unit_test_generation"]))
        self.assertIs(payload["stream"], False)
        self.assertEqual(payload["keep_alive"], "30s")
        self.assertEqual(
            payload["options"],
            {
                "temperature": 0.0,
                "top_p": 1.0,
                "repeat_penalty": 1.0,
                "num_ctx": 4096,
                "num_thread": 2,
                "num_predict": 160,
                "seed": 42,
            },
        )
        self.assertEqual(result["response"], DEFAULT_RESPONSE["message"]["content"])
        self.assertEqual(result["eval_count"], 42)
        self.assertEqual(result["done_reason"], "stop")
        self.assertAlmostEqual(result["tokens_per_s"], 42.0)
        self.assertGreaterEqual(result["wall_s"], 0.0)

    def test_route_map_and_default_order(self) -> None:
        self.assertEqual(
            run_demo.DEMO_ORDER,
            ["unit_test_generation", "code_refactoring", "code_generation"],
        )
        self.assertEqual(set(run_demo.ROUTING), set(run_demo.DEMO_RECORDS))
        self.assertEqual(
            run_demo.ROUTING["unit_test_generation"],
            "slm-qwen15-sft-v3:q4_k_m",
        )
        self.assertEqual(
            run_demo.ROUTING["code_generation"],
            "slm-qwen3-base:q4_k_m",
        )

    def test_timeout_is_reported_as_runtime_error(self) -> None:
        with MockOllama(delay_s=0.5) as mock:
            with self.assertRaisesRegex(RuntimeError, "failed or timed out"):
                run_demo.run_one(
                    "code_generation",
                    "slm-qwen3-base:q4_k_m",
                    host=mock.host,
                    num_ctx=4096,
                    num_thread=2,
                    num_predict=16,
                    timeout_s=0.1,
                )

    def test_invalid_json_is_reported_as_runtime_error(self) -> None:
        with MockOllama(body=b"{not-json") as mock:
            with self.assertRaisesRegex(RuntimeError, "failed or timed out"):
                run_demo.run_one(
                    "unit_test_generation",
                    "slm-qwen15-sft-v3:q4_k_m",
                    host=mock.host,
                    num_ctx=4096,
                    num_thread=2,
                    num_predict=16,
                    timeout_s=5,
                )

    def test_http_error_is_reported_as_runtime_error(self) -> None:
        with MockOllama(status=500) as mock:
            with self.assertRaisesRegex(RuntimeError, "failed or timed out"):
                run_demo.run_one(
                    "code_refactoring",
                    "slm-qwen15-sft-v3:q4_k_m",
                    host=mock.host,
                    num_ctx=4096,
                    num_thread=2,
                    num_predict=16,
                    timeout_s=5,
                )

    def test_main_redacts_blocked_output(self) -> None:
        dangerous = {
            "message": {
                "role": "assistant",
                "content": "import os\nos.system('rm -rf /')\n",
            },
            "eval_count": 10,
            "eval_duration": 1_000_000_000,
            "done_reason": "stop",
        }
        with MockOllama(response=dangerous) as mock, tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo.json"
            argv = [
                "run_demo.py",
                "--task",
                "unit_test_generation",
                "--host",
                mock.host,
                "--json-out",
                str(output),
            ]
            with (
                patch.object(run_demo, "require_memory"),
                patch.object(run_demo, "unload_model"),
                patch.object(sys, "argv", argv),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                status = run_demo.main()

            self.assertEqual(status, 0)
            record = json.loads(output.read_text(encoding="utf-8"))
            self.assertFalse(record[0]["filter"]["allowed"])
            self.assertIn("redacted", record[0]["response"])
            self.assertNotIn("os.system", record[0]["response"])

    def test_main_uses_route_and_writes_json(self) -> None:
        with MockOllama() as mock, tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo.json"
            argv = [
                "run_demo.py",
                "--task",
                "unit_test_generation",
                "--host",
                mock.host,
                "--json-out",
                str(output),
            ]
            with (
                patch.object(run_demo, "require_memory"),
                patch.object(run_demo, "unload_model"),
                patch.object(sys, "argv", argv),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                status = run_demo.main()

            self.assertEqual(status, 0)
            self.assertEqual(len(mock.requests), 1)
            self.assertEqual(
                mock.requests[0]["payload"]["model"],
                run_demo.ROUTING["unit_test_generation"],
            )
            record = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(len(record), 1)
            self.assertEqual(record[0]["task"], "unit_test_generation")
            self.assertEqual(record[0]["model"], run_demo.ROUTING["unit_test_generation"])


if __name__ == "__main__":
    unittest.main()
