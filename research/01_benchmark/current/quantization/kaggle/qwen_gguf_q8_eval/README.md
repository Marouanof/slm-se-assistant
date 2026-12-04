# Qwen GGUF Q8_0 deployment evaluation

Kaggle T4 notebook that evaluates the **8-bit deployment profile** on the same
six-task benchmark, private tests and isolated execution sandbox as the Q4_K_M
run.

**Status:** the notebook was pushed to Kaggle on 2026-12-04
(`merouanefaik/qwen-gguf-q8-eval`, version 1) and was still queued at the last
check. Do not claim Q8_0 metrics until the output ZIP is downloaded and
verified.

## Routing

| Task | Model | Quantization |
|---|---|---|
| `code_generation` | Qwen2.5-Coder-3B-Instruct | Q8_0 |
| `bug_detection` | Qwen2.5-Coder-3B-Instruct | Q8_0 |
| `code_completion` | Qwen2.5-Coder-3B-Instruct | Q8_0 |
| `code_refactoring` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q8_0 |
| `code_explanation` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q8_0 |
| `unit_test_generation` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q8_0 |

The custom 1.5B Q8_0 GGUF comes from the attached `qwen15-sft-v3-gguf` kernel
output. The 3B base Q8_0 GGUF is the official
`Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` file.

## Source and regeneration

The evaluation logic is not duplicated. `gen_notebook.py` reads the validated
Q4 notebook, changes only the quantization labels, filenames, profile names and
result directory, and writes `qwen-gguf-q8-eval.ipynb`.

```powershell
python research\01_benchmark\current\quantization\kaggle\qwen_gguf_q8_eval\gen_notebook.py
```

## Run

```powershell
kaggle kernels push `
  -p research\01_benchmark\current\quantization\kaggle\qwen_gguf_q8_eval
kaggle kernels status merouanefaik/qwen-gguf-q8-eval
```

The run is private. It attaches the private benchmark dataset and the GGUF
kernel output. Generated code is scored in the embedded subprocess sandbox and
is never executed in the host process.

## Output

Download the result JSONL files only; do not commit raw generations or weights.

```powershell
kaggle kernels output merouanefaik/qwen-gguf-q8-eval `
  -p "$env:TEMP\q8_eval_jsonl" `
  --file-pattern "results/quantization_q8/.*\.jsonl$"
```

Expected tasks: `code_generation` (242), `code_explanation` (93),
`bug_detection` (97), `code_refactoring` (60), `unit_test_generation` (85),
`code_completion` (93), for 670 examples total.
