"""Structure-preserving context compression and token reduction.

Prompt cost in the workflow is dominated by the pull-request diff carried into
every node and into the tool loop. This module trims that context to a token
budget while keeping exactly the lines a reviewer needs — file headers and
changed ``+``/``-`` lines — and collapsing long runs of unchanged context. The
saving is *measured* (estimated tokens before vs after), never assumed, so the
LLMOps dashboard can report real token reduction.

Deterministic and dependency-free: the estimators are conservative (≈4 characters
per token), and compression only ever applies when the context actually exceeds
its budget.
"""

from __future__ import annotations

import re

# Conservative estimate for code/English: ~4 characters per token.
CHARS_PER_TOKEN = 4

# Lines that carry review signal in a unified diff.
_DIFF_HEADER = re.compile(r"^(?:diff --git|index |\+\+\+ |--- |@@ )")
_CHANGED = re.compile(r"^[+-]")


def estimate_tokens(text: str) -> int:
    """Approximate token count for ``text`` (ceil of len/4)."""
    return (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


def _looks_like_diff(text: str) -> bool:
    return "@@ " in text or "diff --git" in text or text.lstrip().startswith(("+++", "---"))


def _compact_diff(lines: list[str]) -> list[str]:
    """Keep headers + changed lines; collapse runs of unchanged context."""
    kept: list[str] = []
    omitted = 0
    for line in lines:
        if _DIFF_HEADER.match(line) or _CHANGED.match(line):
            if omitted:
                kept.append(f"           ... ({omitted} unchanged line(s) omitted)")
                omitted = 0
            kept.append(line)
        else:
            omitted += 1
    if omitted:
        kept.append(f"           ... ({omitted} unchanged line(s) omitted)")
    return kept


def _hard_trim(text: str, budget_tokens: int) -> str:
    """Last-resort trim: keep the head and tail inside the character budget."""
    budget_chars = budget_tokens * CHARS_PER_TOKEN
    if len(text) <= budget_chars:
        return text
    half = max(0, budget_chars // 2)
    head, tail = text[:half], text[-half:]
    return f"{head}\n... (middle truncated to fit the token budget) ...\n{tail}"


def compress_context(text: str, budget_tokens: int) -> dict:
    """Compress ``text`` to ``budget_tokens`` and report the measured saving.

    Returns ``{"text", "compressed", "tokensBefore", "tokensAfter",
    "tokensSaved"}``. When the input already fits, it is returned unchanged with
    ``compressed=False`` and a saving of 0 — nothing is trimmed without cause.
    """
    original = text or ""
    before = estimate_tokens(original)
    if before <= budget_tokens:
        return {
            "text": original,
            "compressed": False,
            "tokensBefore": before,
            "tokensAfter": before,
            "tokensSaved": 0,
        }

    if _looks_like_diff(original):
        compacted = "\n".join(_compact_diff(original.splitlines()))
    else:
        compacted = original

    if estimate_tokens(compacted) > budget_tokens:
        compacted = _hard_trim(compacted, budget_tokens)

    after = estimate_tokens(compacted)
    return {
        "text": compacted,
        "compressed": True,
        "tokensBefore": before,
        "tokensAfter": after,
        "tokensSaved": max(0, before - after),
    }
