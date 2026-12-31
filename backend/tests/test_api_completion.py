"""Tests for the single-shot code-completion endpoint (api/completion.py).

The SLM call is stubbed at the ``api.completion.complete`` seam (the same seam
the other model-backed endpoints use), so the endpoint's contract — routing to
the ``code_completion`` task, prompt shaping and bounds — is exercised without
a live inference server.
"""

from __future__ import annotations

from agents.llm_client import LLMError


def _fake_complete(text: str = "    return a + b\n"):
    async def _inner(messages, **kwargs):
        _inner.calls.append({"messages": messages, **kwargs})
        return {
            "text": text,
            "usage": {
                "model": "slm-qwen3-base:q4_k_m",
                "prompt_tokens": 11,
                "completion_tokens": 5,
            },
        }

    _inner.calls = []
    return _inner


def test_completion_routes_to_code_completion_task(client, monkeypatch):
    fake = _fake_complete("    return a + b\n")
    monkeypatch.setattr("api.completion.complete", fake)

    resp = client.post(
        "/api/completion",
        json={"prefix": "def add(a, b):\n", "language": "python"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["completion"] == "    return a + b\n"
    assert body["task"] == "code_completion"
    assert body["model"] == "slm-qwen3-base:q4_k_m"

    # The gateway routing header/task is set, the prefix is sent to the model,
    # and the token budget defaults to the completion-sized bound.
    call = fake.calls[0]
    assert call["task"] == "code_completion"
    assert call["max_tokens"] == 128
    user_message = call["messages"][-1]["content"]
    assert "def add(a, b):" in user_message


def test_completion_includes_suffix_when_supplied(client, monkeypatch):
    fake = _fake_complete("    pass\n")
    monkeypatch.setattr("api.completion.complete", fake)

    resp = client.post(
        "/api/completion",
        json={"prefix": "def f():\n", "suffix": "\nprint(f())\n", "language": "python"},
    )

    assert resp.status_code == 200
    user_message = fake.calls[0]["messages"][-1]["content"]
    # The suffix stays inline after an explicit cursor marker so the base
    # model completes *between* prefix and suffix instead of continuing at
    # EOF (which echoed the file's last line, e.g. `return grade`).
    assert "def f():\n<<<CURSOR>>>\nprint(f())" in user_message


def test_completion_strips_repeated_context(client, monkeypatch):
    # Model re-emits the line before the cursor and runs on into the suffix.
    fake = _fake_complete("def f():\n    return 1\n\ndef g():\n")
    monkeypatch.setattr("api.completion.complete", fake)

    resp = client.post(
        "/api/completion",
        json={
            "prefix": "def f():\n",
            "suffix": "\ndef g():\n    pass\n",
            "language": "python",
        },
    )

    assert resp.status_code == 200
    assert resp.json()["completion"].strip() == "return 1"


def test_completion_requires_a_prefix(client):
    resp = client.post("/api/completion", json={"prefix": "   "})
    assert resp.status_code == 422
    assert resp.json()["detail"]["error"]["code"] == "EMPTY_PREFIX"


def test_completion_clamps_max_tokens(client, monkeypatch):
    fake = _fake_complete()
    monkeypatch.setattr("api.completion.complete", fake)

    resp = client.post("/api/completion", json={"prefix": "x = 1\n", "max_tokens": 99999})

    assert resp.status_code == 200
    assert fake.calls[0]["max_tokens"] == 256


def test_completion_surfaces_contract_error(client, monkeypatch):
    async def _boom(messages, **kwargs):
        raise LLMError("MODEL_OVERLOADED", "single-flight busy", status=503, retry_after_ms=1500)

    monkeypatch.setattr("api.completion.complete", _boom)

    resp = client.post("/api/completion", json={"prefix": "x = 1\n"})

    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "MODEL_OVERLOADED"


def test_completion_strips_a_markdown_fence(client, monkeypatch):
    fake = _fake_complete("```python\n    return a + b\n```")
    monkeypatch.setattr("api.completion.complete", fake)

    resp = client.post("/api/completion", json={"prefix": "def add(a, b):\n"})

    assert resp.status_code == 200
    # The fence the base model sometimes adds is removed so the code inserts verbatim.
    assert resp.json()["completion"].strip() == "return a + b"


def test_clean_completion_leaves_plain_code_untouched():
    from api.completion import _clean_completion

    assert _clean_completion("    return a + b\n") == "    return a + b\n"
    assert _clean_completion("x = 1") == "x = 1"


def test_strip_repeated_context_leaves_genuine_continuation_untouched():
    from api.completion import _strip_repeated_context

    genuine = "(price, discount_percent):\n    return price - price * discount_percent / 100\n"
    assert (
        _strip_repeated_context(
            genuine,
            "def correct_version_of_total_with_discount",
            "\n\ndef add_to_cart(item, cart=[]):\n",
        )
        == genuine
    )
