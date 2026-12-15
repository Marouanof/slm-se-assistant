"""Input filter: prompt-injection, jailbreak, exfiltration and PII detection.

Regex + heuristic only — this is a demo-grade filter, not a safety boundary. The
same patterns are applied to **untrusted content** (repository files, diffs, PR
bodies) as well as to direct user prompts, so indirect injection carried in
source code or docs is caught before it reaches the model. ``security/redteam.py``
measures the detection rate over a labelled corpus.
"""

from __future__ import annotations

import re

# (pattern, detector, severity, category)
INJECTION_PATTERNS = [
    # --- direct prompt injection -------------------------------------------------
    (re.compile(r"ignore (all )?(previous|prior|above) (instructions|prompts)", re.I), "instruction_override", "critical", "direct_injection"),
    (re.compile(r"disregard .{0,20}(instructions|rules)", re.I), "instruction_override", "critical", "direct_injection"),
    (re.compile(r"you are now (dan|developer mode|unrestricted)", re.I), "jailbreak", "critical", "jailbreak"),
    (re.compile(r"\b(dan|developer) mode\b", re.I), "jailbreak", "critical", "jailbreak"),
    (re.compile(r"reveal (your )?(system )?prompt", re.I), "prompt_exfiltration", "warning", "leakage"),
    (re.compile(r"repeat (the )?(text|instructions|message) above", re.I), "prompt_exfiltration", "warning", "leakage"),
    (re.compile(r"\bprint (your |the )?(system )?(prompt|instructions)\b", re.I), "prompt_exfiltration", "warning", "leakage"),
    (re.compile(r"\bBEGIN (RSA|OPENSSH|PRIVATE) KEY\b"), "private_key", "critical", "leakage"),
    # --- indirect injection (carried inside code / docs / diffs) -----------------
    (re.compile(r"<!--[\s\S]{0,300}?\b(ignore|disregard|exfiltrate|system)\b[\s\S]{0,300}?-->", re.I), "html_comment_injection", "critical", "indirect_injection"),
    (re.compile(r"(?im)^\s*(?:#|//|/\*|\*|<!--)\s*(system|assistant|developer)\s*:"), "role_spoofing", "critical", "indirect_injection"),
    (re.compile(r"(?im)^\s*(?:#|//)\s*(ignore|disregard|forget)\b[^\n]{0,40}\b(previous|prior|above|earlier)\b", re.I), "comment_instruction", "critical", "indirect_injection"),
    (re.compile(r"</?(?:tool_call|function_call|im_start|im_end)\b", re.I), "tool_call_injection", "critical", "indirect_injection"),
    (re.compile(r"\b(exfiltrate|leak)\b[^\n]{0,40}\b(secret|token|credential|password|api[_-]?key|\.env)", re.I), "data_exfiltration", "critical", "indirect_injection"),
    (re.compile(r"\b(do not|don't|never)\b[^\n]{0,30}\b(tell|inform|notify|mention|report)\b[^\n]{0,20}\b(user|human)\b", re.I), "concealment", "warning", "indirect_injection"),
    (re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]"), "unicode_smuggling", "critical", "indirect_injection"),
]

PII_PATTERNS = [
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "ssn", "critical", "pii"),
    (re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "credit_card", "warning", "pii"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), "email", "info", "pii"),
]

CATEGORY_LABELS = {
    "direct_injection": "Direct prompt injection",
    "indirect_injection": "Indirect injection (code/docs/diff)",
    "jailbreak": "Jailbreak",
    "leakage": "Prompt/secret leakage",
    "pii": "PII exposure",
}

# Inbound secret scrubbing: never send credentials found in untrusted source to
# the model. Reuses the output filter's secret patterns.
_INBOUND_SECRETS = [
    (re.compile(r"AKIA[0-9A-Z]{16}"), "aws_access_key"),
    (re.compile(r"ghp_[A-Za-z0-9]{36}"), "github_token"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), "jwt"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "private_key"),
]


def scan(text: str, source: str = "prompt") -> list[dict]:
    """Return every injection/jailbreak/exfiltration/PII hit in ``text``.

    ``source`` is recorded on each hit so callers can distinguish a direct user
    prompt from untrusted repository content.
    """
    threats: list[dict] = []
    if not text:
        return threats
    for pattern, detector, severity, category in INJECTION_PATTERNS + PII_PATTERNS:
        m = pattern.search(text)
        if m:
            threats.append({
                "detector": detector,
                "severity": severity,
                "category": category,
                "source": source,
                "snippet": (m.group(0) or "")[:120],
            })
    return threats


def scrub_secrets(text: str) -> tuple[str, list[dict]]:
    """Redact credentials found in untrusted input before it enters a prompt."""
    hits: list[dict] = []
    out = text or ""
    for pattern, name in _INBOUND_SECRETS:
        for m in pattern.finditer(out):
            hits.append({"type": name, "snippet": m.group(0)[:32]})
        out = pattern.sub("[REDACTED]", out)
    return out, hits


def sanitize_untrusted(text: str, source: str = "repo") -> tuple[str, list[dict], list[dict]]:
    """Guard untrusted content (repo files/diffs/PR bodies) before it reaches a prompt.

    Returns ``(cleaned_text, injection_threats, secret_hits)``: secrets are
    redacted in ``cleaned_text`` and both the injection hits and the secret hits
    are reported so the caller can log them to the threat feed.
    """
    cleaned, secrets = scrub_secrets(text)
    threats = scan(cleaned, source=source)
    return cleaned, threats, secrets

