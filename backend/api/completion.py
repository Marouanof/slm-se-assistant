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

CURSOR_MARKER = "<<<CURSOR>>>"

SYSTEM_PROMPT = (
    "You are a code completion engine. Output only raw code, no markdown "
    "fences, no prose, no explanation. Begin exactly at the cursor: if the "
    "cursor is at the end of an incomplete line, your first characters must "
    "continue that same line (do not re-output any code before the cursor, "
    "and do not start a new line unless the cursor is at a line start). "
    "Finish the incomplete line and any body it needs so the resulting file "
    "is syntactically valid, inferring names and behaviour from the similar "
    "code around the cursor. Stop before the code after the cursor; never "
    "repeat it. Match the surrounding language, indentation and style. If "
    "no continuation is warranted, return an empty string."
)


class CompletionBody(BaseModel):
    prefix: str
    suffix: str | None = None
    language: str | None = None
    max_tokens: int = 128
    temperature: float = 0.0
    fail: str | None = None


def _prompt(body: CompletionBody) -> str:
    """Shape the request as one inline fill-in-the-middle task.

    The base SLM follows a single marked-up code block far more reliably than
    separate before/after fences: with separate blocks (and the whole file
    sent as the prefix) it continued at EOF and echoed the file's last line
    instead of completing the incomplete line at the cursor. Placing
    ``<<<CURSOR>>>`` exactly where the insertion belongs — and telling the
    model to continue that same line — makes it finish e.g. a ``def name``
    line and infer its body from the similar code above it.
    """
    prefix = body.prefix[-MAX_PREFIX_CHARS:]
    suffix = body.suffix[:MAX_SUFFIX_CHARS] if body.suffix else ""
    parts: list[str] = []
    if body.language:
        parts.append(f"Language: {body.language}")
    if suffix.strip():
        parts.append(
            f"Complete the code at {CURSOR_MARKER}. The cursor is at the END "
            "of the incomplete last line before the marker. Your output must "
            "begin exactly at the cursor, continuing that same line (do NOT "
            "re-output any text before the cursor, and do NOT start a new "
            "line unless the cursor is at a line start). Finish that line "
            "and any function body it needs so the file is syntactically "
            "valid, inferring parameter names and behaviour from the similar "
            "code above. Stop before the code after the marker; do not "
            "repeat it. Output ONLY the inserted code:\n\n"
            f"{prefix}{CURSOR_MARKER}{suffix}"
        )
    else:
        parts.append(
            "Continue the code below exactly where it ends. The code ends "
            "at the cursor: if it ends mid-line, your output must first "
            "finish that incomplete last line (do NOT re-output any code "
            "already shown, and do NOT start a new line unless the cursor "
            "is at a line start), then add any body it needs, inferring "
            "names and behaviour from the similar code above. Output ONLY "
            f"the inserted code:\n\n{prefix}"
        )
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


def _strip_repeated_context(completion: str, prefix: str, suffix: str | None) -> str:
    """Drop leading/trailing lines that merely repeat the surrounding code.

    Base models often re-emit the line before the cursor (e.g. the whole
    ``def name`` line) or run on into the first line after it. Inserting
    either verbatim would duplicate code, so trim whole-line repetitions of
    the prefix tail / suffix head. Genuine continuations are untouched.
    """
    if not completion.strip():
        return completion
    lines = completion.splitlines(keepends=True)

    # Leading repetition of the last non-empty prefix lines.
    prefix_lines = [ln for ln in prefix.splitlines() if ln.strip()]
    while lines and prefix_lines and lines[0].strip() and lines[0].strip() == prefix_lines[-1].strip():
        lines.pop(0)
        prefix_lines.pop()

    # Trailing repetition of the first non-empty suffix lines.
    suffix_lines = [ln for ln in (suffix or "").splitlines() if ln.strip()]
    while lines and suffix_lines:
        last = lines[-1]
        if not last.strip():  # trailing blank lines may precede the repeated line
            lines.pop()
            continue
        if last.strip() == suffix_lines[0].strip():
            lines.pop()
            suffix_lines.pop(0)
            continue
        break
    return "".join(lines)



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
    cleaned = _clean_completion(result["text"])
    return {
        "completion": _strip_repeated_context(cleaned, body.prefix, body.suffix),
        "model": usage.get("model") or model_for_task(COMPLETION_TASK),
        "task": COMPLETION_TASK,
        "usage": usage,
    }
