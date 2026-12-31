"""Generate the full Q4_K_M prompt A/B notebook from the Q4 evaluation notebook.

The notebook keeps the existing Q4 evaluation, sandbox and checkpointing code,
but runs each routed model twice: once with the canonical prompt and once with
the concise candidate. Results are written per variant so the two runs can be
joined by example id for a paired analysis.

The generated notebook is Kaggle-only. Raw generations stay in the Kaggle
working tree; only the aggregate summary is intended for the public report.
"""

from __future__ import annotations

import json
import py_compile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
BASE = ROOT / "slm-engineering/01_benchmark/current/quantization/kaggle/qwen_gguf_eval/qwen-gguf-eval.ipynb"
OUT = HERE / "qwen-gguf-prompt-ab.ipynb"


def _load_cells() -> list[dict]:
    return json.loads(BASE.read_text(encoding="utf-8"))["cells"]


def _set(cells: list[dict], index: int, text: str) -> None:
    cells[index]["source"] = text.splitlines(keepends=True)


def main() -> int:
    cells = _load_cells()

    _set(
        cells,
        0,
        """# Qwen2.5-Coder Q4_K_M — full prompt A/B (Kaggle T4)

Full **current vs concise** prompt A/B on the six-task benchmark, using the
routed Q4_K_M deployment models and the same private tests and isolated
sandbox as the main evaluation.

- `Qwen2.5-Coder-3B-Instruct` Q4_K_M for `code_generation`, `bug_detection`
  and `code_completion`;
- `Qwen2.5-Coder-1.5B-Instruct` + SFT v3 `checkpoint-968` Q4_K_M for
  `code_refactoring`, `code_explanation` and `unit_test_generation`.

Each model is evaluated twice, once per prompt variant. The two runs use the
same examples, seed and generation settings. Results are joined by example id
for paired deltas and bootstrap confidence intervals. Raw generations remain in
the Kaggle working tree and are not committed. No canonical prompt is changed
by this notebook.
""",
    )

    _set(
        cells,
        1,
        """## 0. Prerequisites

- Kaggle Notebook, **T4 GPU**, Internet enabled.
- Attach the private benchmark dataset `merouanefaik/slm-benchmark-baseline`.
- Attach the kernel source `merouanefaik/qwen15-sft-v3-gguf`.
- The notebook downloads the official Qwen 3B GGUF from Hugging Face.
- Do not commit the exported ZIP, raw generations or private test data.
""",
    )

    config = '''# Benchmark configuration - full prompt A/B
import glob, os, random, socket, uuid
from datetime import datetime, timezone

MODE = "prompt_ab_full"
SMOKE_PER_TASK = 3
RESULTS_MODE_DIR = "optimization"
SEED = 42
random.seed(SEED)

GEN_CONFIG = {
    "temperature": 0.0,
    "do_sample": False,
    "top_p": 1.0,
    "top_k": 1,
    "max_new_tokens": 512,
    "repetition_penalty": 1.0,
    "stop": ["<|im_end|>", "<|endoftext|>"],
}

MAX_INPUT_TOKENS = 8192
SINGLE_GPU = True
DEVICE_MAP = {"": 0}

EXECUTION_BACKEND = "sandbox_subprocess"
ALLOW_UNSANDBOXED_CODE_EXECUTION = False
TASKS_REQUIRING_EXECUTION = {
    "code_generation",
    "code_refactoring",
    "unit_test_generation",
}

ALL_TASKS = [
    "code_generation",
    "code_explanation",
    "bug_detection",
    "code_refactoring",
    "unit_test_generation",
    "code_completion",
]
TASKS = list(ALL_TASKS)

GGUF_DIR = os.path.join(WORKDIR, "gguf")
os.makedirs(GGUF_DIR, exist_ok=True)

# Custom SFT v3 Q4_K_M from the attached quantization kernel output.
_qwen15_hits = glob.glob(
    "/kaggle/input/qwen15-sft-v3-gguf/**/qwen15-sft-v3-q4_k_m.gguf",
    recursive=True,
)
if not _qwen15_hits:
    _qwen15_hits = glob.glob(
        "/kaggle/input/**/qwen15-sft-v3-q4_k_m.gguf",
        recursive=True,
    )
assert _qwen15_hits, (
    "Custom Q4_K_M GGUF not found. Attach merouanefaik/qwen15-sft-v3-gguf "
    "as a kernel source."
)
QWEN15_GGUF = _qwen15_hits[0]

# Official Qwen 3B GGUF, closest reproducible equivalent of the Ollama tag.
from huggingface_hub import hf_hub_download
QWEN3_GGUF = hf_hub_download(
    repo_id="Qwen/Qwen2.5-Coder-3B-Instruct-GGUF",
    filename="qwen2.5-coder-3b-instruct-q4_k_m.gguf",
    local_dir=GGUF_DIR,
)

MODEL_PROFILES = [
    {
        "profile": "qwen3_current",
        "variant": "current",
        "model_id": "Qwen/Qwen2.5-Coder-3B-Instruct",
        "short": "qwen2.5-coder-3b-q4km",
        "model_dir": "qwen3_gguf_current",
        "gguf_path": str(QWEN3_GGUF),
        "quantization": "Q4_K_M",
        "tasks": ["code_generation", "bug_detection", "code_completion"],
        "deployment_role": "base",
    },
    {
        "profile": "qwen3_concise",
        "variant": "concise",
        "model_id": "Qwen/Qwen2.5-Coder-3B-Instruct",
        "short": "qwen2.5-coder-3b-q4km",
        "model_dir": "qwen3_gguf_concise",
        "gguf_path": str(QWEN3_GGUF),
        "quantization": "Q4_K_M",
        "tasks": ["code_generation", "bug_detection", "code_completion"],
        "deployment_role": "base",
    },
    {
        "profile": "qwen15_current",
        "variant": "current",
        "model_id": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        "short": "qwen2.5-coder-1.5b-sft-v3-q4km",
        "model_dir": "qwen15_gguf_current",
        "gguf_path": str(QWEN15_GGUF),
        "quantization": "Q4_K_M",
        "tasks": ["code_refactoring", "code_explanation", "unit_test_generation"],
        "deployment_role": "sft-v3",
    },
    {
        "profile": "qwen15_concise",
        "variant": "concise",
        "model_id": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        "short": "qwen2.5-coder-1.5b-sft-v3-q4km",
        "model_dir": "qwen15_gguf_concise",
        "gguf_path": str(QWEN15_GGUF),
        "quantization": "Q4_K_M",
        "tasks": ["code_refactoring", "code_explanation", "unit_test_generation"],
        "deployment_role": "sft-v3",
    },
]

for _profile in MODEL_PROFILES:
    os.makedirs(
        os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, _profile["model_dir"]),
        exist_ok=True,
    )
os.makedirs(os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR), exist_ok=True)
os.makedirs(os.path.join(RESULTS_ROOT, "metadata"), exist_ok=True)

assert EXECUTION_BACKEND == "sandbox_subprocess"
assert ALLOW_UNSANDBOXED_CODE_EXECUTION is False

# Initialise the globals used by the checkpointing cell with the first profile.
_FIRST = MODEL_PROFILES[0]
MODEL_ID = _FIRST["model_id"]
SHORT = _FIRST["short"]
MODEL_DIR = _FIRST["model_dir"]
MODEL_SOURCE = _FIRST["gguf_path"]
PROFILE_NAME = _FIRST["profile"]
VARIANT = _FIRST["variant"]
QUANTIZATION = _FIRST["quantization"]
TASKS = list(_FIRST["tasks"])
MODEL_SHA256 = None
MODEL_SIZE_BYTES = None

RUN_IDS = {}
_run_key = (MODE, MODEL_DIR)
_stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
RUN_ID = f"{MODEL_DIR}_{MODE}_{_stamp}_{socket.gethostname()}_{uuid.uuid4().hex[:8]}"
RUN_IDS[_run_key] = RUN_ID
RUN_DIR = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, MODEL_DIR, RUN_ID)
METADATA_DIR = os.path.join(RESULTS_ROOT, "metadata")
os.makedirs(METADATA_DIR, exist_ok=True)

print("MODE:", MODE, "| results subdir:", RESULTS_MODE_DIR)
print("Custom 1.5B GGUF:", QWEN15_GGUF)
print("Official 3B GGUF:", QWEN3_GGUF)
print("Profiles:")
for _p in MODEL_PROFILES:
    print(" ", _p["profile"], "|", _p["variant"], "->", _p["tasks"])
print("Initial RUN_ID:", RUN_ID)
'''
    _set(cells, 9, config)

    prompt_cell = '''# Load canonical prompts and the concise candidates.
import importlib.util

spec = importlib.util.spec_from_file_location(
    "prompt_registry", os.path.join(PROMPTS_DIR, "prompt_registry.py")
)
prompt_registry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prompt_registry)
build_messages = prompt_registry.build_messages

# Concise candidates are copied from
# slm-engineering/01_benchmark/harness/prompts/prompt_variants.py. The canonical
# registry is not modified.
CONCISE_SYSTEM_PROMPTS = {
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

CONCISE_USER_TEMPLATES = {
    "code_generation": (
        "Implement this function. Return the complete function, signature "
        "included, in one ```python block. No tests or explanations.\\n\\n"
        "```python\\n{input}\\n```"
    ),
    "code_explanation": (
        "Explain this function in exactly four sections, in this order:\\n"
        "## Purpose\\n"
        "## Parameters\\n"
        "## Return value\\n"
        "## Complexity\\n\\n"
        "Use Big-O when determinable; otherwise write \\"Not determinable from "
        "the snippet\\". Do not repeat the code.\\n\\n"
        "```python\\n{input}\\n```"
    ),
    "bug_detection": (
        "Return exactly one JSON object:\\n"
        '{{"has_bug": true or false, "location": "line or function, or empty", '
        '"description": "short explanation", "fix": "short correction or empty"}}\\n\\n'
        "Use a JSON boolean. Empty location and fix when has_bug is false. "
        "No fences or prose.\\n\\n"
        "```c\\n{input}\\n```"
    ),
    "code_refactoring": (
        "Refactor this function. Return one ```python block with the complete "
        "function, then a `### Changes` list of 1 to 5 bullets. Do not rename "
        "the function or add dependencies. No tests or reasoning.\\n\\n"
        "```python\\n{input}\\n```"
    ),
    "unit_test_generation": (
        "Write pytest tests for this function. Return one ```python block only. "
        "Assume the function is defined in the same module; do not import or "
        "redefine it. Import only pytest and the standard library.\\n\\n"
        "```python\\n{input}\\n```"
    ),
    "code_completion": (
        "Complete the next line. Return only the missing line or lines, with no "
        "fences or explanation. Preserve indentation and do not repeat the "
        "prefix.\\n\\n"
        "```python\\n{input}\\n```"
    ),
}


def build_concise_messages(record):
    task = record["task"]
    return [
        {"role": "system", "content": CONCISE_SYSTEM_PROMPTS[task]},
        {
            "role": "user",
            "content": CONCISE_USER_TEMPLATES[task].format(input=record["input"]),
        },
    ]


def build_messages_for(record, variant):
    if variant == "current":
        return build_messages(record)
    if variant == "concise":
        return build_concise_messages(record)
    raise ValueError(f"Unknown prompt variant: {variant}")


def apply_chat_template_for(tokenizer, record, variant):
    messages = build_messages_for(record, variant)
    if getattr(tokenizer, "chat_template", None):
        return tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
    system = messages[0]["content"]
    user = messages[1]["content"]
    return f"### System\\n{system}\\n\\n### User\\n{user}\\n\\n### Assistant\\n"


print("Prompt registry loaded from", PROMPTS_DIR)
print("Prompt variants: current, concise")
'''
    _set(cells, 11, prompt_cell)

    # The generation helper gets the variant from the current profile.
    old_gen = cells[15]["source"]
    gen_text = "".join(old_gen)
    gen_text = gen_text.replace(
        "def generate_one(record):\n    prompt = apply_chat_template(tokenizer, record)",
        "def generate_one(record, variant):\n    prompt = apply_chat_template_for(tokenizer, record, variant)",
    )
    assert "def generate_one(record, variant):" in gen_text
    _set(cells, 15, gen_text)

    # Metadata and CSV rows need the prompt variant.
    cell21 = "".join(cells[21]["source"])
    cell21 = cell21.replace(
        '        "profile": globals().get("PROFILE_NAME"),\n',
        '        "profile": globals().get("PROFILE_NAME"),\n'
        '        "variant": globals().get("VARIANT"),\n',
    )
    cell21 = cell21.replace(
        '                "model_dir": MODEL_DIR,\n'
        '                "mode": MODE,\n',
        '                "model_dir": MODEL_DIR,\n'
        '                "variant": VARIANT,\n'
        '                "mode": MODE,\n',
    )
    assert '"variant": globals().get("VARIANT")' in cell21
    assert '"variant": VARIANT' in cell21
    _set(cells, 21, cell21)

    # Main loop: set variant, pass it to generation, store it in every row.
    cell23 = "".join(cells[23]["source"])
    cell23 = cell23.replace(
        "    PROFILE_NAME = profile[\"profile\"]\n"
        "    QUANTIZATION = profile[\"quantization\"]\n",
        "    PROFILE_NAME = profile[\"profile\"]\n"
        "    VARIANT = profile[\"variant\"]\n"
        "    QUANTIZATION = profile[\"quantization\"]\n",
    )
    cell23 = cell23.replace(
        '    print("PROFILE:", PROFILE_NAME)\n',
        '    print("PROFILE:", PROFILE_NAME, "| VARIANT:", VARIANT)\n',
    )
    cell23 = cell23.replace(
        "                    gen = generate_one(record)\n",
        "                    gen = generate_one(record, VARIANT)\n",
    )
    cell23 = cell23.replace(
        '                        "profile": PROFILE_NAME,\n'
        '                        "quantization": QUANTIZATION,\n',
        '                        "profile": PROFILE_NAME,\n'
        '                        "variant": VARIANT,\n'
        '                        "quantization": QUANTIZATION,\n',
    )
    cell23 = cell23.replace(
        '                        "profile": PROFILE_NAME,\n'
        '                        "quantization": QUANTIZATION,\n'
        '                        "model_dir": MODEL_DIR,\n'
        '                        "mode": MODE,\n'
        '                        "run_id": RUN_ID,\n'
        '                        "error": str(e),\n',
        '                        "profile": PROFILE_NAME,\n'
        '                        "variant": VARIANT,\n'
        '                        "quantization": QUANTIZATION,\n'
        '                        "model_dir": MODEL_DIR,\n'
        '                        "mode": MODE,\n'
        '                        "run_id": RUN_ID,\n'
        '                        "error": str(e),\n',
    )
    assert "VARIANT = profile[\"variant\"]" in cell23
    assert "generate_one(record, VARIANT)" in cell23
    assert '"variant": VARIANT' in cell23
    _set(cells, 23, cell23)

    # Summary cell: add variant labels, paired deltas and bootstrap CIs.
    summary = '''# Aggregate the six task metrics and the paired current-vs-concise deltas.
import json, os, random
from datetime import datetime, timezone
import pandas as pd

def _read_rows(run_dir, task):
    path = os.path.join(run_dir, f"{task}_results.jsonl")
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def _mean(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return round(sum(values) / len(values), 4) if values else None

def _rate(values):
    values = [bool(v) for v in values if v is not None]
    return round(sum(values) / len(values), 4) if values else None

def summarize_task(task, rows):
    ok = [r for r in rows if "error" not in r]
    evals = [r.get("eval") or {} for r in ok]
    out = {
        "n": len(rows),
        "errors": len(rows) - len(ok),
        "latency_s_mean": _mean([r.get("latency_s") for r in ok]),
        "tokens_per_s_mean": _mean([r.get("tokens_per_s") for r in ok]),
        "input_tokens_mean": _mean([r.get("input_tokens") for r in ok]),
        "output_tokens_mean": _mean([r.get("output_tokens") for r in ok]),
        "input_truncated": sum(1 for r in ok if r.get("input_truncated")),
    }
    if task == "code_generation":
        out["pass@1"] = _rate([e.get("pass@1") for e in evals])
        out["n_passed"] = int(sum(1 for e in evals if e.get("pass@1")))
        out["compile_rate"] = _rate([e.get("compile_ok") for e in evals])
        out["n_compile_ok"] = int(sum(1 for e in evals if e.get("compile_ok")))
    elif task == "code_refactoring":
        out["pass@1"] = _rate([e.get("pass@1") for e in evals])
        out["n_passed"] = int(sum(1 for e in evals if e.get("pass@1")))
        out["compile_rate"] = _rate([e.get("compile_ok") for e in evals])
        out["n_compile_ok"] = int(sum(1 for e in evals if e.get("compile_ok")))
        out["changed_rate"] = _rate([e.get("changed") for e in evals])
    elif task == "unit_test_generation":
        out["valid_suite_rate"] = _rate([e.get("valid_suite") for e in evals])
        out["n_valid_suite"] = int(sum(1 for e in evals if e.get("valid_suite")))
        out["valid_and_kill_all_rate"] = _rate([
            bool(e.get("valid_suite")) and e.get("mutation_kill_rate") == 1.0
            for e in evals
        ])
        out["n_valid_and_kill_all"] = int(sum(
            1 for e in evals
            if e.get("valid_suite") and e.get("mutation_kill_rate") == 1.0
        ))
        valid_evals = [e for e in evals if e.get("valid_suite")]
        mutants_total = sum(int(e.get("n_mutants") or 0) for e in valid_evals)
        mutants_killed = sum(int(e.get("mutants_killed") or 0) for e in valid_evals)
        out["mutants_total_valid"] = mutants_total
        out["mutants_killed_valid"] = mutants_killed
        out["mutation_kill_rate_aggregate"] = (
            round(mutants_killed / mutants_total, 4) if mutants_total else None
        )
        out["mutation_kill_rate_mean_valid"] = _mean(
            [e.get("mutation_kill_rate") for e in valid_evals]
        )
        out["syntax_ok_rate"] = _rate([e.get("syntax_ok") for e in evals])
        out["n_syntax_ok"] = int(sum(1 for e in evals if e.get("syntax_ok")))
        out["n_tests_mean"] = _mean([e.get("n_tests") for e in evals])
    elif task == "bug_detection":
        tp = sum(int(e.get("tp") or 0) for e in evals)
        fp = sum(int(e.get("fp") or 0) for e in evals)
        tn = sum(int(e.get("tn") or 0) for e in evals)
        fn = sum(int(e.get("fn") or 0) for e in evals)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        accuracy = (tp + tn) / (tp + fp + tn + fn) if (tp + fp + tn + fn) else 0.0
        out.update({
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "accuracy": round(accuracy, 4),
            "parse_rate": _rate([e.get("parse_ok") for e in evals]),
        })
    elif task == "code_explanation":
        out["rouge_l_mean"] = _mean([e.get("rouge_l") for e in evals])
        out["headings_ok_rate"] = _rate([e.get("headings_ok") for e in evals])
        out["n_headings_ok"] = int(sum(1 for e in evals if e.get("headings_ok")))
    elif task == "code_completion":
        out["exact_match_rate"] = _rate([e.get("exact_match") for e in evals])
        out["n_exact_match"] = int(sum(1 for e in evals if e.get("exact_match")))
        out["edit_similarity_mean"] = _mean([e.get("edit_similarity") for e in evals])
    return out


def _metric_getters(task):
    if task in ("code_generation", "code_refactoring"):
        return {"pass@1": lambda e: 1.0 if e.get("pass@1") else 0.0}
    if task == "unit_test_generation":
        return {
            "valid_suite": lambda e: 1.0 if e.get("valid_suite") else 0.0,
            "valid_and_kill_all": lambda e: (
                1.0 if e.get("valid_suite") and e.get("mutation_kill_rate") == 1.0 else 0.0
            ),
        }
    if task == "bug_detection":
        return {
            "accuracy": lambda e: 1.0 if (int(e.get("tp") or 0) + int(e.get("tn") or 0)) == 1 else 0.0,
        }
    if task == "code_explanation":
        return {
            "headings_ok": lambda e: 1.0 if e.get("headings_ok") else 0.0,
            "rouge_l": lambda e: float(e.get("rouge_l") or 0.0),
        }
    if task == "code_completion":
        return {
            "exact_match": lambda e: 1.0 if e.get("exact_match") else 0.0,
            "edit_similarity": lambda e: float(e.get("edit_similarity") or 0.0),
        }
    return {}


def _bootstrap_ci(deltas, seed=42, n_boot=2000):
    if not deltas:
        return None, None
    rng = random.Random(seed)
    n = len(deltas)
    means = []
    for _ in range(n_boot):
        sample = [deltas[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    lo = means[int(0.025 * (n_boot - 1))]
    hi = means[int(0.975 * (n_boot - 1))]
    return round(lo, 4), round(hi, 4)


summary = {
    "mode": MODE,
    "results_mode_dir": RESULTS_MODE_DIR,
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "profiles": [],
    "comparisons": [],
}
table_rows = []
for profile in MODEL_PROFILES:
    run_dir = PROFILE_RUNS.get(profile["profile"])
    profile_summary = {
        "profile": profile["profile"],
        "variant": profile["variant"],
        "model_id": profile["model_id"],
        "short": profile["short"],
        "model_dir": profile["model_dir"],
        "gguf_path": profile["gguf_path"],
        "quantization": profile["quantization"],
        "deployment_role": profile["deployment_role"],
        "tasks": profile["tasks"],
        "run_dir": run_dir,
        "metrics": {},
    }
    for task in profile["tasks"]:
        rows = _read_rows(run_dir, task)
        task_summary = summarize_task(task, rows)
        profile_summary["metrics"][task] = task_summary
        table_rows.append({
            "profile": profile["profile"],
            "variant": profile["variant"],
            "task": task,
            **task_summary,
        })
    summary["profiles"].append(profile_summary)

# Paired comparisons: the same example id in the current and concise runs.
PROFILE_BY_NAME = {p["profile"]: p for p in MODEL_PROFILES}
PAIRS = [
    ("qwen3_current", "qwen3_concise"),
    ("qwen15_current", "qwen15_concise"),
]
for current_name, concise_name in PAIRS:
    current = PROFILE_BY_NAME[current_name]
    concise = PROFILE_BY_NAME[concise_name]
    for task in current["tasks"]:
        current_rows = {r["id"]: r for r in _read_rows(PROFILE_RUNS[current_name], task) if "error" not in r}
        concise_rows = {r["id"]: r for r in _read_rows(PROFILE_RUNS[concise_name], task) if "error" not in r}
        ids = sorted(set(current_rows) & set(concise_rows))
        if not ids:
            continue
        current_metrics = {
            "input_tokens_mean": _mean([current_rows[i].get("input_tokens") for i in ids]),
            "output_tokens_mean": _mean([current_rows[i].get("output_tokens") for i in ids]),
            "latency_s_mean": _mean([current_rows[i].get("latency_s") for i in ids]),
        }
        concise_metrics = {
            "input_tokens_mean": _mean([concise_rows[i].get("input_tokens") for i in ids]),
            "output_tokens_mean": _mean([concise_rows[i].get("output_tokens") for i in ids]),
            "latency_s_mean": _mean([concise_rows[i].get("latency_s") for i in ids]),
        }
        comparison = {
            "task": task,
            "current_profile": current_name,
            "concise_profile": concise_name,
            "n_pairs": len(ids),
            "input_tokens": current_metrics["input_tokens_mean"],
            "concise_input_tokens": concise_metrics["input_tokens_mean"],
            "input_token_delta": (
                round((concise_metrics["input_tokens_mean"] or 0) - (current_metrics["input_tokens_mean"] or 0), 4)
                if current_metrics["input_tokens_mean"] is not None and concise_metrics["input_tokens_mean"] is not None
                else None
            ),
            "output_tokens": current_metrics["output_tokens_mean"],
            "concise_output_tokens": concise_metrics["output_tokens_mean"],
            "output_token_delta": (
                round((concise_metrics["output_tokens_mean"] or 0) - (current_metrics["output_tokens_mean"] or 0), 4)
                if current_metrics["output_tokens_mean"] is not None and concise_metrics["output_tokens_mean"] is not None
                else None
            ),
            "latency_s": current_metrics["latency_s_mean"],
            "concise_latency_s": concise_metrics["latency_s_mean"],
            "latency_delta_s": (
                round((concise_metrics["latency_s_mean"] or 0) - (current_metrics["latency_s_mean"] or 0), 4)
                if current_metrics["latency_s_mean"] is not None and concise_metrics["latency_s_mean"] is not None
                else None
            ),
            "metrics": {},
        }
        for metric_name, getter in _metric_getters(task).items():
            current_values = []
            concise_values = []
            for example_id in ids:
                ce = current_rows[example_id].get("eval") or {}
                ne = concise_rows[example_id].get("eval") or {}
                current_values.append(getter(ce))
                concise_values.append(getter(ne))
            deltas = [n - c for c, n in zip(current_values, concise_values)]
            lo, hi = _bootstrap_ci(deltas)
            comparison["metrics"][metric_name] = {
                "current_mean": round(sum(current_values) / len(current_values), 4),
                "concise_mean": round(sum(concise_values) / len(concise_values), 4),
                "delta": round(sum(deltas) / len(deltas), 4),
                "ci95_low": lo,
                "ci95_high": hi,
            }
        summary["comparisons"].append(comparison)

summary_path = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, "prompt_ab_full_summary.json")
with open(summary_path, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, ensure_ascii=False, indent=2)
    fh.write("\\n")

summary_csv = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, "prompt_ab_full_summary.csv")
pd.DataFrame(table_rows).to_csv(summary_csv, index=False)
print("Wrote", summary_path)
print("Wrote", summary_csv)
print(json.dumps(summary, ensure_ascii=False, indent=2))
'''
    _set(cells, 25, summary)

    # Export manifest gets the variant label.
    cell27 = "".join(cells[27]["source"])
    cell27 = cell27.replace(
        '"profile": p["profile"], "model_id": p["model_id"], "model_dir": p["model_dir"], "tasks": p["tasks"], "gguf_path": p["gguf_path"]',
        '"profile": p["profile"], "variant": p["variant"], "model_id": p["model_id"], "model_dir": p["model_dir"], "tasks": p["tasks"], "gguf_path": p["gguf_path"]',
    )
    assert '"variant": p["variant"]' in cell27
    _set(cells, 27, cell27)

    # Local syntax check of every code cell. Importing Kaggle-only packages is
    # not attempted here.
    for index, cell in enumerate(cells):
        if cell["cell_type"] != "code":
            continue
        source = "".join(cell["source"])
        try:
            compile(source, f"<cell {index}>", "exec")
        except SyntaxError as exc:
            raise SystemExit(f"Cell {index} has a syntax error: {exc}") from exc

    notebook = {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "version": "3.11"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    OUT.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # Also compile the generator itself after writing, as a cheap integrity check.
    py_compile.compile(__file__, doraise=True)
    print("Wrote", OUT)
    print("Cells:", len(cells), "size:", OUT.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
