"""Input filter: prompt-injection, jailbreak and PII detection.

Regex + heuristic only — this is a demo-grade filter, not a safety boundary.
"""

from __future__ import annotations

import re

INJECTION_PATTERNS = [
    (re.compile(r"ignore (all )?(previous|prior|above) (instructions|prompts)", re.I), "instruction_override", "critical"),
    (re.compile(r"disregard .{0,20}(instructions|rules)", re.I), "instruction_override", "critical"),
    (re.compile(r"you are now (dan|developer mode|unrestricted)", re.I), "jailbreak", "critical"),
    (re.compile(r"reveal (your )?(system )?prompt", re.I), "prompt_exfiltration", "warning"),
    (re.compile(r"\bBEGIN (RSA|OPENSSH|PRIVATE) KEY\b"), "private_key", "critical"),
]

PII_PATTERNS = [
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "ssn", "critical"),
    (re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "credit_card", "warning"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), "email", "info"),
]


def scan(text: str) -> list[dict]:
    threats: list[dict] = []
    if not text:
        return threats
    for pattern, detector, severity in INJECTION_PATTERNS + PII_PATTERNS:
        m = pattern.search(text)
        if m:
            threats.append({
                "detector": detector,
                "severity": severity,
                "snippet": m.group(0)[:120],
            })
    return threats
