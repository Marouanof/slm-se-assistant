# Qwen GGUF Q8_0 deployment evaluation

Kaggle T4 notebook that evaluates the **8-bit deployment profile** on the same
six-task benchmark, private tests and isolated execution sandbox as the Q4_K_M
run.

**Status:** `COMPLETE` on Kaggle
(`merouanefaik/qwen-gguf-q8-eval`, version 1). The run completed `670/670`
examples with `0` errors and `0` truncated inputs; `18/18` output files were
verified against `SHA256SUMS.txt`. Q8_0 is a reference, not the deployment
recommendation.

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
python slm-engineering\01_benchmark\current\quantization\kaggle\qwen_gguf_q8_eval\gen_notebook.py
```

## Run

```powershell
kaggle kernels push `
  -p slm-engineering\01_benchmark\current\quantization\kaggle\qwen_gguf_q8_eval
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

Actual tasks: `code_generation` (242), `bug_detection` (100),
`code_completion` (83), `code_refactoring` (60), `code_explanation` (100),
`unit_test_generation` (85), for 670 examples total.

## Results

| Profile | Task | n | Primary metric | Value |
|---|---|---:|---|---:|
| `qwen3_base_q8_0` | `code_generation` | 242 | pass@1 | 0.7397 |
| `qwen3_base_q8_0` | `bug_detection` | 100 | F1 | 0.5565 |
| `qwen3_base_q8_0` | `code_completion` | 83 | exact match | 0.3012 |
| `qwen15_sft_v3_q8_0` | `code_refactoring` | 60 | pass@1 | 0.9833 |
| `qwen15_sft_v3_q8_0` | `code_explanation` | 100 | ROUGE-L | 0.2085 |
| `qwen15_sft_v3_q8_0` | `unit_test_generation` | 85 | valid + kill all | 0.4588 |

Q4_K_M remains the deployment choice. Q8_0 is `1.67-1.72x` larger, has
`20-27%` lower token throughput on the same T4 run, and is `4.7` points lower
on the unit-test valid-suite rate. Full comparison:
[`../../quantized_report.md`](../../quantized_report.md). Machine-readable
metrics: [`../../q8_eval_summary.json`](../../q8_eval_summary.json);
provenance: [`../../q8_eval_provenance.json`](../../q8_eval_provenance.json).
