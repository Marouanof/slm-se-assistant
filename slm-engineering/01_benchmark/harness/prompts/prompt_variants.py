"""Concise prompt variants for the token/prompt optimization experiment.

The canonical prompts live in ``prompt_registry.py`` and are not modified here.
These variants keep the output contract but remove repeated wording. They are
only candidates: a quality A/B is required before changing the deployment
prompts. The 3-example/task pilot is in
``current/optimization/prompt_ab.md``; no variant was adopted.
"""

from __future__ import annotations

from typing import Any

CONCISE_SYSTEM_PROMPTS: dict[str, str] = {
    "code_generation": (
        "Senior Python engineer. Return one complete, executable function in a "
        "single ```python block. No tests, examples or explanations."
    ),
    "code_explanation": (
        "Senior engineer. Explain Python code accurately and concisely. Do not "
        "invent behaviour."
    ),
    "bug_detection": (
        "Senior C reviewer. Decide whether the function has a defect, using only "
        "the code. Do not speculate."
    ),
    "code_refactoring": (
        "Senior Python engineer. Refactor without changing observable behaviour. "
        "Preserve the signature, return values and errors. No new dependencies."
    ),
    "unit_test_generation": (
        "Senior Python test engineer. Write executable pytest tests covering "
        "normal, boundary and error cases. No network, services or filesystem "
        "fixtures."
    ),
    "code_completion": (
        "Python autocomplete. Return only the next line or lines. No fences and "
        "no explanation."
    ),
}

CONCISE_USER_TEMPLATES: dict[str, str] = {
    "code_generation": (
        "Implement this function. Return the complete function, signature "
        "included, in one ```python block. No tests or explanations.\n\n"
        "```python\n{input}\n```"
    ),
    "code_explanation": (
        "Explain this function in exactly four sections, in this order:\n"
        "## Purpose\n"
        "## Parameters\n"
        "## Return value\n"
        "## Complexity\n\n"
        "Use Big-O when determinable; otherwise write \"Not determinable from "
        "the snippet\". Do not repeat the code.\n\n"
        "```python\n{input}\n```"
    ),
    "bug_detection": (
        "Return exactly one JSON object:\n"
        '{{"has_bug": true or false, "location": "line or function, or empty", '
        '"description": "short explanation", "fix": "short correction or empty"}}\n\n'
        "Use a JSON boolean. Empty location and fix when has_bug is false. "
        "No fences or prose.\n\n"
        "```c\n{input}\n```"
    ),
    "code_refactoring": (
        "Refactor this function. Return one ```python block with the complete "
        "function, then a `### Changes` list of 1 to 5 bullets. Do not rename "
        "the function or add dependencies. No tests or reasoning.\n\n"
        "```python\n{input}\n```"
    ),
    "unit_test_generation": (
        "Write pytest tests for this function. Return one ```python block only. "
        "Assume the function is defined in the same module; do not import or "
        "redefine it. Import only pytest and the standard library.\n\n"
        "```python\n{input}\n```"
    ),
    "code_completion": (
        "Complete the next line. Return only the missing line or lines, with no "
        "fences or explanation. Preserve indentation and do not repeat the "
        "prefix.\n\n"
        "```python\n{input}\n```"
    ),
}


def render_concise_user(record: dict[str, Any]) -> str:
    task = record["task"]
    if task not in CONCISE_USER_TEMPLATES:
        raise KeyError(f"Unknown task: {task}")
    return CONCISE_USER_TEMPLATES[task].format(input=record["input"])


def build_concise_messages(record: dict[str, Any]) -> list[dict[str, str]]:
    task = record["task"]
    if task not in CONCISE_SYSTEM_PROMPTS:
        raise KeyError(f"Unknown task: {task}")
    return [
        {"role": "system", "content": CONCISE_SYSTEM_PROMPTS[task]},
        {"role": "user", "content": render_concise_user(record)},
    ]
