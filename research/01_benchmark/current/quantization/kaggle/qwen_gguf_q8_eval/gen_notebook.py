#!/usr/bin/env python3
"""Generate the Q8_0 evaluation notebook from the validated Q4 notebook.

The Q4 notebook is the source of truth for the evaluation logic. This script
only changes the quantization labels, GGUF filenames, profile names, result
directories and the 3B official filename. It does not copy or reimplement the
benchmark, sandbox or scoring code.

Run from this directory:
    python gen_notebook.py
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
Q4_NOTEBOOK = HERE.parent / "qwen_gguf_eval" / "qwen-gguf-eval.ipynb"
OUT = HERE / "qwen-gguf-q8-eval.ipynb"

REPLACEMENTS = (
    ("Q4_K_M", "Q8_0"),
    ("qwen15-sft-v3-q4_k_m.gguf", "qwen15-sft-v3-q8_0.gguf"),
    ("qwen2.5-coder-3b-instruct-q4_k_m.gguf", "qwen2.5-coder-3b-instruct-q8_0.gguf"),
    ("qwen3_base_q4_k_m", "qwen3_base_q8_0"),
    ("qwen15_sft_v3_q4_k_m", "qwen15_sft_v3_q8_0"),
    ("qwen2.5-coder-3b-q4km", "qwen2.5-coder-3b-q8"),
    ("qwen2.5-coder-1.5b-sft-v3-q4km", "qwen2.5-coder-1.5b-sft-v3-q8"),
    ('"model_dir": "qwen3_gguf"', '"model_dir": "qwen3_gguf_q8"'),
    ('"model_dir": "qwen15_gguf"', '"model_dir": "qwen15_gguf_q8"'),
    ('RESULTS_MODE_DIR = "quantization"', 'RESULTS_MODE_DIR = "quantization_q8"'),
)


def main() -> None:
    notebook = json.loads(Q4_NOTEBOOK.read_text(encoding="utf-8"))
    changed = 0
    for cell in notebook["cells"]:
        source = "".join(cell["source"])
        new_source = source
        for old, new in REPLACEMENTS:
            if old in new_source:
                new_source = new_source.replace(old, new)
                changed += 1
        if new_source != source:
            cell["source"] = new_source.splitlines(keepends=True)

    # Make the provenance explicit in the title cell.
    first = "".join(notebook["cells"][0]["source"])
    if "Q8_0" not in first:
        raise SystemExit("Q8_0 title replacement did not apply")

    OUT.write_text(
        json.dumps(notebook, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {len(notebook['cells'])} cells, {changed} replacements)")


if __name__ == "__main__":
    main()
