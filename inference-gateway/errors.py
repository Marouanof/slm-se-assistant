"""Contract error codes and Ollama→contract error mapping.

The gateway must emit `{"error":{"code","message","retryAfterMs"}}` for six codes
(see docs/contract.md and docs/implementation.md §5.7), because the app's error UI
is keyed on the code.
"""

from __future__ import annotations


class LLMError(RuntimeError):
    """A contract error carried up to the HTTP layer."""

    def __init__(self, code: str, message: str, status: int = 500,
                 retry_after_ms: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.retry_after_ms = retry_after_ms

    def body(self) -> dict:
        error: dict = {"code": self.code, "message": self.message}
        if self.retry_after_ms is not None:
            error["retryAfterMs"] = self.retry_after_ms
        return {"error": error}


# `?fail=<CODE>` hook (mirrors mock-llm) so scripts/contract_test.py can exercise
# every code deterministically. (status, message, retryAfterMs)
FAIL_CODES: dict[str, tuple[int, str, int | None]] = {
    "MODEL_OVERLOADED": (503, "Queue depth 42", 3000),
    "MODEL_NOT_READY": (503, "Model is loading weights (est. 45s)", None),
    "CONTEXT_EXCEEDED": (413, "Context length 9250 exceeds limit 8192", None),
    "RATE_LIMITED": (429, "Rate limit exceeded", 2000),
    "SANDBOX_FAILED": (502, "Sandbox container exited with code 137", None),
    "INTERNAL": (500, "Internal inference error", None),
}


def fail_for(code: str) -> LLMError | None:
    """Return the canned LLMError for a `?fail=` code, or None if unknown."""
    spec = FAIL_CODES.get(code.upper())
    if spec is None:
        return None
    status, message, retry_after_ms = spec
    return LLMError(code.upper(), message, status, retry_after_ms)


def map_ollama_error(status: int, message: str) -> LLMError:
    """Translate an Ollama HTTP/stream error into a contract LLMError (§5.7)."""
    text = (message or "").lower()

    if "context length" in text or "exceeds the available context" in text or "too large" in text:
        return LLMError("CONTEXT_EXCEEDED", message or "context length exceeded", 413)
    if status == 429 or "too many requests" in text:
        return LLMError("RATE_LIMITED", message or "rate limit exceeded", 429, 2000)
    if status == 404 or "not found" in text:
        return LLMError("MODEL_NOT_READY", message or "model not found", 503)
    if "loading" in text or "not loaded" in text or "try again" in text or "starting" in text:
        return LLMError("MODEL_NOT_READY", message or "model is loading", 503)
    if status in (502, 503, 504) or "timeout" in text or "unreachable" in text:
        return LLMError("MODEL_OVERLOADED", message or "inference server busy", 503, 3000)
    return LLMError("INTERNAL", message or f"inference error {status}", status or 500)
