"""Generate the Qwen2.5-7B-Instruct Q4_K_M generalist baseline notebook.

The notebook reuses the existing Q4 evaluation, private tests, sandbox and
checkpointing code. It changes only the model profile: one general-purpose
7B model, evaluated on all six tasks with the canonical prompts.

The model is a single-file Q4_K_M GGUF from bartowski (the official Qwen repo
splits the same quantization into two files). The tokenizer comes from the
original Qwen2.5-7B-Instruct repository. This is a generalist baseline, not a
code-specialized model, and it is not an Ollama deployment tag.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
BASE = ROOT / "slm-engineering/01_benchmark/current/quantization/kaggle/qwen_gguf_eval/qwen-gguf-eval.ipynb"
OUT = HERE / "qwen7b-generalist-baseline.ipynb"


def _set(cells: list[dict], index: int, text: str) -> None:
    cells[index]["source"] = text.splitlines(keepends=True)


def main() -> int:
    cells = json.loads(BASE.read_text(encoding="utf-8"))["cells"]

    _set(
        cells,
        0,
        """# Qwen2.5-7B-Instruct Q4_K_M — generalist baseline (Kaggle T4)

Full six-task evaluation of a larger **general-purpose** instruct model, using
the same canonical prompts, private tests and isolated sandbox as the deployment
runs.

- Model: `Qwen2.5-7B-Instruct`, Q4_K_M GGUF.
- It is not fine-tuned on this benchmark and is not code-specialized.
- One model is loaded on one T4; generated code is never executed in the host
  process.
- Raw generations remain in the Kaggle working tree and are not committed.

This baseline answers a different question from the SLM routing: whether a
larger generalist model buys enough quality to justify its latency, memory and
deployment cost. No routing decision is changed by this notebook.
""",
    )

    _set(
        cells,
        1,
        """## 0. Prerequisites

- Kaggle Notebook, **T4 GPU**, Internet enabled.
- Attach the private benchmark dataset `merouanefaik/slm-benchmark-baseline`.
- No SFT or GGUF kernel source is needed for this baseline.
- Do not commit the exported ZIP, raw generations or private test data.
""",
    )

    config = '''# Benchmark configuration - generalist baseline\nimport os, random, socket, uuid\nfrom datetime import datetime, timezone\n\nMODE = "full"\nSMOKE_PER_TASK = 3\nRESULTS_MODE_DIR = "baseline_generalist"\nSEED = 42\nrandom.seed(SEED)\n\nGEN_CONFIG = {\n    "temperature": 0.0,\n    "do_sample": False,\n    "top_p": 1.0,\n    "top_k": 1,\n    "max_new_tokens": 512,\n    "repetition_penalty": 1.0,\n    "stop": ["<|im_end|>", "<|endoftext|>"],\n}\n\nMAX_INPUT_TOKENS = 8192\nSINGLE_GPU = True\nDEVICE_MAP = {"": 0}\n\nEXECUTION_BACKEND = "sandbox_subprocess"\nALLOW_UNSANDBOXED_CODE_EXECUTION = False\nTASKS_REQUIRING_EXECUTION = {\n    "code_generation",\n    "code_refactoring",\n    "unit_test_generation",\n}\n\nALL_TASKS = [\n    "code_generation",\n    "code_explanation",\n    "bug_detection",\n    "code_refactoring",\n    "unit_test_generation",\n    "code_completion",\n]\nTASKS = list(ALL_TASKS)\n\nGGUF_DIR = os.path.join(WORKDIR, "gguf")\nos.makedirs(GGUF_DIR, exist_ok=True)\n\n# Single-file Q4_K_M. The official Qwen repo splits this quantization into two\n# files; bartowski's single file is easier to load reproducibly with llama-cpp.\nfrom huggingface_hub import hf_hub_download\nQWEN7B_GGUF = hf_hub_download(\n    repo_id="bartowski/Qwen2.5-7B-Instruct-GGUF",\n    filename="Qwen2.5-7B-Instruct-Q4_K_M.gguf",\n    local_dir=GGUF_DIR,\n)\n\nMODEL_PROFILES = [\n    {\n        "profile": "qwen7b_generalist_q4_k_m",\n        "model_id": "Qwen/Qwen2.5-7B-Instruct",\n        "short": "qwen2.5-7b-instruct-q4km",\n        "model_dir": "qwen7b_generalist",\n        "gguf_path": str(QWEN7B_GGUF),\n        "quantization": "Q4_K_M",\n        "tasks": list(ALL_TASKS),\n        "deployment_role": "generalist-baseline",\n    },\n]\n\nfor _profile in MODEL_PROFILES:\n    os.makedirs(\n        os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, _profile["model_dir"]),\n        exist_ok=True,\n    )\nos.makedirs(os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR), exist_ok=True)\nos.makedirs(os.path.join(RESULTS_ROOT, "metadata"), exist_ok=True)\n\nassert EXECUTION_BACKEND == "sandbox_subprocess"\nassert ALLOW_UNSANDBOXED_CODE_EXECUTION is False\n\n# Initialise the globals used by the checkpointing cell with the first profile.\n_FIRST = MODEL_PROFILES[0]\nMODEL_ID = _FIRST["model_id"]\nSHORT = _FIRST["short"]\nMODEL_DIR = _FIRST["model_dir"]\nMODEL_SOURCE = _FIRST["gguf_path"]\nPROFILE_NAME = _FIRST["profile"]\nQUANTIZATION = _FIRST["quantization"]\nTASKS = list(_FIRST["tasks"])\nMODEL_SHA256 = None\nMODEL_SIZE_BYTES = None\n\nRUN_IDS = {}\n_run_key = (MODE, MODEL_DIR)\n_stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")\nRUN_ID = f"{MODEL_DIR}_{MODE}_{_stamp}_{socket.gethostname()}_{uuid.uuid4().hex[:8]}"\nRUN_IDS[_run_key] = RUN_ID\nRUN_DIR = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, MODEL_DIR, RUN_ID)\nMETADATA_DIR = os.path.join(RESULTS_ROOT, "metadata")\nos.makedirs(METADATA_DIR, exist_ok=True)\n\nprint("MODE:", MODE, "| results subdir:", RESULTS_MODE_DIR)\nprint("Generalist GGUF:", QWEN7B_GGUF)\nprint("Profiles:")\nfor _p in MODEL_PROFILES:\n    print(" ", _p["profile"], "->", _p["tasks"])\nprint("Initial RUN_ID:", RUN_ID)\n'''
    _set(cells, 9, config)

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
    print("Wrote", OUT)
    print("Cells:", len(cells), "size:", OUT.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
