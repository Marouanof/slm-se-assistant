"""Model-name resolution and generation parameters for the inference gateway.

Single source of truth for: task→tag routing, app model aliases→tag, and the
per-profile generation options. Sourced from the handoff `model_manifest.json`
(see docs/implementation.md §1.2, §1.3, §5.2).
"""

from __future__ import annotations

import os

# --------------------------------------------------------------------------------------
# Ollama tags shipped by the 3-model laptop profile (§1.2)
# --------------------------------------------------------------------------------------

DEFAULT_TAG = os.environ.get("ROUTING_DEFAULT_TAG", "slm-qwen3-base:q4_k_m")

# Authoritative task routing from model_manifest.json.
TASK_ROUTING: dict[str, str] = {
    "code_generation": "slm-qwen3-base:q4_k_m",
    "bug_detection": "slm-qwen3-base:q4_k_m",
    "code_completion": "slm-qwen3-base:q4_k_m",
    "code_refactoring": "slm-qwen15-sft-v3:q4_k_m",
    "code_explanation": "slm-qwen15-sft-v3:q4_k_m",
    "unit_test_generation": "slm-qwen15-sft-v3:q4_k_m",
}

# The app's own task labels (backend/api/evaluation.py TASKS) → canonical task ids.
APP_TASK_ALIASES: dict[str, str] = {
    "code-gen": "code_generation",
    "completion": "code_completion",
    "bug-detect": "bug_detection",
    "explain": "code_explanation",
    "refactor": "code_refactoring",
    "test-gen": "unit_test_generation",
}

# Model strings the app sends today → Ollama tag (§5.2).
MODEL_ALIASES: dict[str, str] = {
    "qwen-7b-lora": "slm-qwen3-base:q4_k_m",
    "qwen-7b": "slm-qwen3-base:q4_k_m",
    "qwen3_base_q4_k_m": "slm-qwen3-base:q4_k_m",
    "slm-qwen3-base:q4_k_m": "slm-qwen3-base:q4_k_m",
    "qwen-1.5b": "slm-qwen15-sft-v3:q4_k_m",
    "qwen15_sft_v3_q4_k_m": "slm-qwen15-sft-v3:q4_k_m",
    "slm-qwen15-sft-v3:q4_k_m": "slm-qwen15-sft-v3:q4_k_m",
    # No Phi artifact ships in the 3-model profile; serve the base tag instead.
    "phi-3.5-mini": "slm-qwen3-base:q4_k_m",
}

# The two tags this gateway knows about (for GET /v1/models).
KNOWN_TAGS: tuple[str, ...] = ("slm-qwen3-base:q4_k_m", "slm-qwen15-sft-v3:q4_k_m")

TAG_QUANT: dict[str, str] = {
    "slm-qwen3-base:q4_k_m": "Q4_K_M",
    "slm-qwen15-sft-v3:q4_k_m": "Q4_K_M",
}

# --------------------------------------------------------------------------------------
# Generation parameters — identical in all three Modelfiles (§1.3, §15.1)
# --------------------------------------------------------------------------------------

NUM_CTX = int(os.environ.get("ROUTING_NUM_CTX", "8192"))
MAX_PREDICT = int(os.environ.get("ROUTING_MAX_PREDICT", "512"))
NUM_THREAD = int(os.environ.get("OLLAMA_NUM_THREAD", "2"))
STOP = ["<|im_end|>", "<|endoftext|>"]

ALLOW_CLIENT_SAMPLING = os.environ.get("ALLOW_CLIENT_SAMPLING", "0") == "1"
ROUTE_BY_PROMPT = os.environ.get("ROUTE_BY_PROMPT", "0") == "1"

# Distinctive phrases from each agent's SYSTEM_PROMPT (backend/agents/*.py) plus the
# evaluation-harness task labels. Used when ROUTE_BY_PROMPT=1 (§5.2 option A).
PROMPT_TASK_HINTS: list[tuple[str, str]] = [
    ("test generation agent", "unit_test_generation"),
    ("test-gen", "unit_test_generation"),
    ("documentation agent", "code_explanation"),
    ("explain", "code_explanation"),
    ("debugging agent", "bug_detection"),
    ("bug-detect", "bug_detection"),
    ("code review agent", "bug_detection"),
    ("code-gen", "code_generation"),
    ("refactor", "code_refactoring"),
]


def resolve_tag(model: str, task: str | None = None, messages: list[dict] | None = None) -> str:
    """Resolve an incoming `model` string to a concrete Ollama tag (§5.2).

    Order: explicit task hint → exact tag → alias → prompt inference → default.
    """
    if task:
        canonical = APP_TASK_ALIASES.get(task, task)
        if canonical in TASK_ROUTING:
            return TASK_ROUTING[canonical]

    key = (model or "").strip().lower()
    if key in KNOWN_TAGS:
        return key
    if key in MODEL_ALIASES:
        return MODEL_ALIASES[key]
    # Manifest profile id case (e.g. Qwen3_Base_Q4_K_M) — normalize before lookup.
    if key in TASK_ROUTING:
        return TASK_ROUTING[key]

    if ROUTE_BY_PROMPT and messages:
        inferred = infer_task_from_prompt(messages)
        if inferred:
            return TASK_ROUTING[inferred]

    return DEFAULT_TAG


def infer_task_from_prompt(messages: list[dict]) -> str | None:
    """Best-effort task inference from the system/user text (§5.2 option A)."""
    text_parts = [
        str(m.get("content", ""))
        for m in messages
        if m.get("role") in ("system", "user")
    ]
    haystack = "\n".join(text_parts).lower()
    for needle, task in PROMPT_TASK_HINTS:
        if needle in haystack:
            return task
    return None


def build_options(client_max_tokens: int | None, client_temperature: float | None) -> dict:
    """Ollama `options` for one request.

    Pins the evaluated greedy configuration; the app sends temperature=0.2 and
    max_tokens=2048, which would invalidate the published benchmark numbers.
    """
    max_tokens = client_max_tokens if client_max_tokens and client_max_tokens > 0 else MAX_PREDICT
    num_predict = min(int(max_tokens), MAX_PREDICT)

    options: dict = {
        "temperature": 0.0,
        "top_p": 1.0,
        "top_k": 1,
        "repeat_penalty": 1.0,
        "repeat_last_n": 64,
        "presence_penalty": 0.0,
        "frequency_penalty": 0.0,
        "seed": 42,
        "num_ctx": NUM_CTX,
        "num_predict": num_predict,
        "num_thread": NUM_THREAD,
        "stop": list(STOP),
    }
    if ALLOW_CLIENT_SAMPLING and client_temperature is not None:
        options["temperature"] = float(client_temperature)
    return options
