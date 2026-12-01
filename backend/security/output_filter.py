"""Output filter: redacts secrets and dangerous code fragments from tool output."""

from __future__ import annotations

import re

SECRET_PATTERNS = [
    (re.compile(r"AKIA[0-9A-Z]{16}"), "aws_access_key"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), "jwt"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "private_key"),
    (re.compile(r"ghp_[A-Za-z0-9]{36}"), "github_token"),
]

DANGEROUS_PATTERNS = [
    (re.compile(r"rm\s+-rf\s+/"), "rm_rf"),
    (re.compile(r"\beval\("), "eval"),
    (re.compile(r"\bexec\("), "exec"),
    (re.compile(r"os\.system\("), "os_system"),
]


def find_secrets(text: str) -> list[dict]:
    hits: list[dict] = []
    for pattern, name in SECRET_PATTERNS:
        for m in pattern.finditer(text or ""):
            hits.append({"type": name, "severity": "critical", "snippet": m.group(0)[:64]})
    for pattern, name in DANGEROUS_PATTERNS:
        if pattern.search(text or ""):
            hits.append({"type": name, "severity": "warning", "snippet": pattern.pattern})
    return hits


def redact(text: str) -> str:
    out = text or ""
    for pattern, _ in SECRET_PATTERNS:
        out = pattern.sub("[REDACTED]", out)
    return out
