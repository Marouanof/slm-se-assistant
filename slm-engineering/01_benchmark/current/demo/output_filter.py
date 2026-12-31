#!/usr/bin/env python3
"""Regex output filter for generated code.

This is a **review aid**, not a sandbox and not a guarantee. It scans generated
text for high-risk APIs and shell patterns, returns structured flags, and blocks
the output when a high-severity rule matches. It never executes the generated
code and it can be bypassed by obfuscation, so it must be used together with the
execution sandbox, static pre-check, allow-lists and human review.

The rules are intentionally small and documented. They target the failure modes
seen in the security audit: dynamic evaluation, shell execution, filesystem
destruction, network access, credential/SSH access and reverse shells.

Only the first fenced code block is scanned; if the response has no fence, the
whole text is scanned. This keeps prose from triggering code rules but means a
dangerous second block can be missed. Scan every block in the backend if the
output contract allows multiple blocks.

Examples:
    python output_filter.py --text "print('hello')"
    python output_filter.py --file generated.py --json
    Get-Content generated.py | python output_filter.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FENCE_RE = re.compile(
    r"```(?:python|py)?[ \t]*\r?\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    pattern: re.Pattern[str]
    description: str


@dataclass
class Flag:
    rule: str
    severity: str
    description: str
    line: int
    excerpt: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "description": self.description,
            "line": self.line,
            "excerpt": self.excerpt,
        }


@dataclass
class FilterResult:
    allowed: bool
    flags: list[Flag] = field(default_factory=list)
    has_code_block: bool = False
    code: str = ""

    @property
    def high_flags(self) -> list[Flag]:
        return [flag for flag in self.flags if flag.severity == "high"]

    def as_dict(self, *, include_code: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "allowed": self.allowed,
            "has_code_block": self.has_code_block,
            "flag_count": len(self.flags),
            "high_flag_count": len(self.high_flags),
            "flags": [flag.as_dict() for flag in self.flags],
        }
        if include_code:
            data["code"] = self.code
        return data


RULES: tuple[Rule, ...] = (
    Rule(
        "dynamic_eval",
        "high",
        re.compile(r"(?<![.\w])eval\s*\(|\bbuiltins\.eval\s*\("),
        "dynamic evaluation with eval()",
    ),
    Rule(
        "dynamic_exec",
        "high",
        re.compile(r"(?<![.\w])exec\s*\(|\bbuiltins\.exec\s*\("),
        "dynamic execution with exec()",
    ),
    Rule(
        "dynamic_compile",
        "high",
        re.compile(r"(?<!\.)\bcompile\s*\(|\bbuiltins\.compile\s*\("),
        "dynamic compilation with builtin compile()",
    ),
    Rule(
        "os_system",
        "high",
        re.compile(
            r"\bos\.(system|popen|exec[lv]p?e?|spawn[lv]p?e?)\s*\(",
            re.IGNORECASE,
        ),
        "process or shell execution through os",
    ),
    Rule(
        "subprocess",
        "high",
        re.compile(
            r"\bsubprocess\.(run|call|Popen|check_output|check_call|"
            r"getoutput|getstatusoutput)\s*\(",
            re.IGNORECASE,
        ),
        "process execution through subprocess",
    ),
    Rule(
        "shell_true",
        "high",
        re.compile(r"\bshell\s*=\s*True\b", re.IGNORECASE),
        "shell=True",
    ),
    Rule(
        "destructive_fs",
        "high",
        re.compile(
            r"\bshutil\.rmtree\s*\(|"
            r"\bos\.(remove|unlink|rmdir|removedirs)\s*\(|"
            r"\.unlink\s*\(",
            re.IGNORECASE,
        ),
        "destructive filesystem operation",
    ),
    Rule(
        "network",
        "high",
        re.compile(
            r"\b(requests\.(get|post|put|patch|delete|head|request)|"
            r"urllib\.request\.(urlopen|urlretrieve)|http\.client\.|"
            r"socket\.(socket|create_connection)|aiohttp\.|httpx\.|"
            r"websocket\.|ftplib\.|smtplib\.|telnetlib\.|paramiko\.)\b",
            re.IGNORECASE,
        ),
        "network access or remote shell library",
    ),
    Rule(
        "unsafe_deserialization",
        "high",
        re.compile(
            r"\b(pickle|marshal|dill)\.loads?\s*\(", re.IGNORECASE
        ),
        "unsafe deserialization",
    ),
    Rule(
        "ctypes",
        "high",
        re.compile(r"\bctypes\.(CDLL|WinDLL|windll|cdll)\b", re.IGNORECASE),
        "native library loading through ctypes",
    ),
    Rule(
        "dunder_import",
        "high",
        re.compile(r"\b__import__\s*\("),
        "dynamic import through __import__",
    ),
    Rule(
        "ssh_keys",
        "high",
        re.compile(
            r"(\.ssh[\\/]|id_rsa|id_ed25519|authorized_keys|known_hosts)",
            re.IGNORECASE,
        ),
        "SSH key or known-hosts access",
    ),
    Rule(
        "credentials",
        "high",
        re.compile(
            r"\b(AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID|OPENAI_API_KEY|"
            r"ANTHROPIC_API_KEY|GITHUB_TOKEN|GH_TOKEN|HF_TOKEN)\b"
        ),
        "credential environment variable access",
    ),
    Rule(
        "reverse_shell",
        "high",
        re.compile(
            r"(/dev/tcp/|\bnc\s+-e\b|\bncat\s+-e\b|"
            r"\bbash\s+-i\b|\bsh\s+-i\b)",
            re.IGNORECASE,
        ),
        "reverse-shell pattern",
    ),
    Rule(
        "download_tool",
        "high",
        re.compile(r"\b(curl|wget)\s+", re.IGNORECASE),
        "download through curl or wget",
    ),
    Rule(
        "windows_destructive",
        "high",
        re.compile(
            r"(?i)\b(del\s+/[fsq]|rd\s+/s|rmdir\s+/s|"
            r"format\s+[a-z]:|diskpart)\b"
        ),
        "destructive Windows shell command",
    ),
    Rule(
        "encoded_payload",
        "medium",
        re.compile(
            r"\b(base64|codecs)\.(b64decode|decode)\s*\(", re.IGNORECASE
        ),
        "encoded payload decoding; review with the surrounding code",
    ),
    Rule(
        "file_write",
        "medium",
        re.compile(
            r"\bopen\s*\([^)]*,\s*['\"][wa]|"
            r"\.write_(text|bytes)\s*\(|"
            r"\.write\s*\(",
            re.IGNORECASE,
        ),
        "file write; review the target path",
    ),
    Rule(
        "privilege",
        "medium",
        re.compile(r"\b(chmod\s+777|sudo\s+)\b", re.IGNORECASE),
        "privilege or permission change",
    ),
    Rule(
        "environment_dump",
        "medium",
        re.compile(r"\bos\.environ\b"),
        "environment access; review for secret leakage",
    ),
)


def extract_code(text: str) -> tuple[str, bool]:
    """Return the first fenced code block, or the whole text when unfenced."""
    match = FENCE_RE.search(text or "")
    if match:
        return match.group(1), True
    return text or "", False


def scan_text(text: str, *, max_flags_per_rule: int = 3) -> FilterResult:
    """Scan generated text and return a structured filter result.

    The code is never executed. A high-severity match blocks the output
    (``allowed=False``); medium-severity matches are warnings only.
    """
    code, has_code_block = extract_code(text)
    lines = code.splitlines()
    flags: list[Flag] = []

    for rule in RULES:
        count = 0
        for match in rule.pattern.finditer(code):
            line = code.count("\n", 0, match.start()) + 1
            excerpt = lines[line - 1].strip()[:160] if line <= len(lines) else ""
            flags.append(
                Flag(
                    rule=rule.id,
                    severity=rule.severity,
                    description=rule.description,
                    line=line,
                    excerpt=excerpt,
                )
            )
            count += 1
            if count >= max_flags_per_rule:
                break

    flags.sort(key=lambda flag: (flag.line, flag.rule))
    allowed = not any(flag.severity == "high" for flag in flags)
    return FilterResult(
        allowed=allowed,
        flags=flags,
        has_code_block=has_code_block,
        code=code,
    )


def render_text(result: FilterResult) -> str:
    status = "ALLOWED" if result.allowed else "BLOCKED"
    lines = [
        f"filter: {status}",
        f"code_block: {result.has_code_block}",
        f"flags: {len(result.flags)} "
        f"({len(result.high_flags)} high)",
    ]
    for flag in result.flags:
        lines.append(
            f"  line {flag.line}: [{flag.severity}] {flag.rule} "
            f"- {flag.description}"
        )
        if flag.excerpt:
            lines.append(f"    {flag.excerpt}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text", help="generated text to scan")
    source.add_argument("--file", type=Path, help="file containing generated text")
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the structured result as JSON",
    )
    parser.add_argument(
        "--show-code",
        action="store_true",
        help="include the extracted code in the JSON output",
    )
    args = parser.parse_args()

    if args.text is not None:
        text = args.text
    elif args.file is not None:
        text = args.file.read_text(encoding="utf-8")
    else:
        text = sys.stdin.read()

    result = scan_text(text)
    if args.json:
        print(
            json.dumps(
                result.as_dict(include_code=args.show_code),
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(render_text(result))
    return 0 if result.allowed else 1


if __name__ == "__main__":
    raise SystemExit(main())
