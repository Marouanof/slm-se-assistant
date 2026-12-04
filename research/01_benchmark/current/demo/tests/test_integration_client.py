#!/usr/bin/env python3
"""Tests for the reference integration client.

They reuse the local mock Ollama server from ``test_ollama_contract``; no
Ollama, model, GPU or network access is needed. Generated code is never
executed.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

DEMO_DIR = Path(__file__).resolve().parents[1]
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))

import integration_client  # noqa: E402
import run_demo  # noqa: E402
from test_ollama_contract import MockOllama  # noqa: E402


class IntegrationClientTests(unittest.TestCase):
    def test_custom_prompt_uses_route_and_canonical_messages(self) -> None:
        prompt = "def add(a: int, b: int) -> int:\n    return a + b\n"
        with MockOllama() as mock:
            result = integration_client.generate(
                "code_generation",
                prompt,
                host=mock.host,
                num_ctx=8192,
                num_thread=2,
                num_predict=16,
                timeout_s=5,
                min_free_gb=0,
            )

        self.assertEqual(len(mock.requests), 1)
        payload = mock.requests[0]["payload"]
        self.assertEqual(payload["model"], "slm-qwen3-base:q4_k_m")
        self.assertEqual(
            payload["messages"],
            run_demo.build_messages({"task": "code_generation", "input": prompt}),
        )
        self.assertEqual(payload["options"]["num_ctx"], 8192)
        self.assertEqual(payload["options"]["num_predict"], 16)
        self.assertTrue(result["filter"]["allowed"])
        self.assertIn("test_add", result["response"])

    def test_blocked_output_is_redacted(self) -> None:
        dangerous = {
            "message": {
                "role": "assistant",
                "content": "import os\nos.system('rm -rf /')\n",
            },
            "eval_count": 10,
            "eval_duration": 1_000_000_000,
            "done_reason": "stop",
        }
        with MockOllama(response=dangerous) as mock:
            result = integration_client.generate(
                "unit_test_generation",
                "def add(a, b):\n    return a + b\n",
                host=mock.host,
                num_predict=16,
                timeout_s=5,
                min_free_gb=0,
            )

        self.assertFalse(result["filter"]["allowed"])
        self.assertIn("redacted", result["response"])
        self.assertNotIn("os.system", result["response"])
        self.assertNotIn("os.system", json.dumps(result))

    def test_unknown_task_is_rejected(self) -> None:
        with self.assertRaises(KeyError):
            integration_client.generate("not_a_task", "x", min_free_gb=0)

    def test_missing_prompt_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            integration_client.generate("code_generation", min_free_gb=0)

    def test_full_six_task_routing(self) -> None:
        self.assertEqual(
            set(integration_client.ROUTING),
            {
                "code_generation",
                "bug_detection",
                "code_completion",
                "code_refactoring",
                "code_explanation",
                "unit_test_generation",
            },
        )
        self.assertEqual(
            integration_client.ROUTING["bug_detection"],
            "slm-qwen3-base:q4_k_m",
        )
        self.assertEqual(
            integration_client.ROUTING["code_completion"],
            "slm-qwen3-base:q4_k_m",
        )
        self.assertEqual(
            integration_client.ROUTING["code_explanation"],
            "slm-qwen15-sft-v3:q4_k_m",
        )

    def test_cli_writes_json(self) -> None:
        with MockOllama() as mock, tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "result.json"
            argv = [
                "integration_client.py",
                "--task",
                "unit_test_generation",
                "--prompt",
                "def add(a, b):\n    return a + b\n",
                "--host",
                mock.host,
                "--min-free-gb",
                "0",
                "--json-out",
                str(output),
            ]
            with (
                patch.object(sys, "argv", argv),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                status = integration_client.main()

            self.assertEqual(status, 0)
            record = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(record["task"], "unit_test_generation")
            self.assertEqual(record["model"], "slm-qwen15-sft-v3:q4_k_m")
            self.assertIn("filter", record)


if __name__ == "__main__":
    unittest.main()
