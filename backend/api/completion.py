"""Single-shot code completion through the SLM inference gateway.

Fill-in-the-middle style: the caller sends the code before the cursor (and
optionally the code after it), and the request is routed to the code-completion
SLM via ``task="code_completion"`` so the gateway applies its authoritative
task→model routing (``slm-qwen3-base:q4_k_m``). Nothing here is mocked: the
returned text is the model's raw continuation of the supplied code.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agents.llm_client import complete
from agents.routing import model_for_task

router = APIRouter(prefix="/api", tags=["completion"])

# Bound the prompt so the request stays a *completion* (short continuation)
# rather than a whole-file generation over the CPU-served SLM.
MAX_PREFIX_CHARS = 8_000
MAX_SUFFIX_CHARS = 2_000
MAX_COMPLETION_TOKENS = 256

COMPLETION_TASK = "code_completion"

SYSTEM_PROMPT = (
    "You are the DevSLM code-completion model. Continue the code exactly at the "
    "cursor. Return only the code that belongs immediately after the cursor — no "
    "prose, no markdown fences, no repetition of the code already shown, and no "
    "explanation. Match the surrounding language, indentation and style. If no "
    "continuation is warranted, return an empty string."
)


class CompletionBody(BaseModel):
    prefix: str
    suffix: str | None = None
    language: str | None = None
    max_tokens: int = 128
    temperature: float = 0.0
    fail: str | None = None


def _prompt(body: CompletionBody) -> str:
    parts: list[str] = []
    if body.language:
        parts.append(f"Language: {body.language}")
    parts.append("Code before the cursor:\n```\n" f"{body.prefix[-MAX_PREFIX_CHARS:]}\n```")
    if body.suffix and body.suffix.strip():
        parts.append("Code after the cursor:\n```\n" f"{body.suffix[:MAX_SUFFIX_CHARS]}\n```")
    parts.append("Continue the code at the cursor. Return only the inserted code.")
    return "\n\n".join(parts)


_FENCE_OPEN = re.compile(r"^\s*`{3,}[^\n]*\n")
_FENCE_CLOSE = re.compile(r"\n?\s*`{3,}\s*$")


def _clean_completion(text: str) -> str:
    """Strip a markdown code fence the base model may wrap the continuation in,
    so the suggestion can be inserted verbatim at the cursor."""
    cleaned = text
    cleaned = _FENCE_OPEN.sub("", cleaned, count=1)
    cleaned = _FENCE_CLOSE.sub("", cleaned, count=1)
    return cleaned



@router.post("/completion")
async def completion(body: CompletionBody):
    """Return the model's continuation of ``prefix`` (real inference, no mock)."""
    if not body.prefix.strip():
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "EMPTY_PREFIX", "message": "prefix is required"}},
        )
    max_tokens = max(1, min(body.max_tokens, MAX_COMPLETION_TOKENS))
    result = await complete(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _prompt(body)},
        ],
        temperature=body.temperature,
        max_tokens=max_tokens,
        fail=body.fail,
        task=COMPLETION_TASK,
    )
    usage = result.get("usage", {}) or {}
    return {
        "completion": _clean_completion(result["text"]),
        "model": usage.get("model") or model_for_task(COMPLETION_TASK),
        "task": COMPLETION_TASK,
        "usage": usage,
    }
