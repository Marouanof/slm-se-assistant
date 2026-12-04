"""Unit tests for the LLM client's contract-error handling and payload shaping."""

from __future__ import annotations

from agents import llm_client


def test_llm_error_as_error_includes_retry_after():
    err = llm_client.LLMError("MODEL_OVERLOADED", "busy", 503, 3000)
    assert err.as_error() == {"code": "MODEL_OVERLOADED", "message": "busy", "retryAfterMs": 3000}


def test_llm_error_as_error_without_retry_after():
    err = llm_client.LLMError("INTERNAL", "boom", 500)
    assert "retryAfterMs" not in err.as_error()
    assert err.status == 500


def test_error_from_parses_contract_body():
    body = b'{"error":{"code":"RATE_LIMITED","message":"slow down","retryAfterMs":2000}}'
    err = llm_client._error_from(429, body)
    assert err.code == "RATE_LIMITED"
    assert err.retry_after_ms == 2000
    assert err.status == 429


def test_error_from_handles_non_json_body():
    err = llm_client._error_from(500, b"not json at all")
    assert err.code == "INTERNAL"


def test_payload_shape_is_frozen_contract():
    payload = llm_client._payload([{"role": "user", "content": "hi"}], "m", 0.2, 128)
    assert payload["stream"] is True
    assert payload["max_tokens"] == 128
    assert payload["model"] == "m"
