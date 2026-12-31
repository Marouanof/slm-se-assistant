# Generalist baseline

This directory contains the aggregate report for a larger general-purpose
model evaluated on the same six tasks, canonical prompts, private tests and
sandbox as the Q4 SLM deployment.

## Model

- `Qwen2.5-7B-Instruct`, Q4_K_M GGUF.
- Single-file bartowski quantization (the official Qwen repository splits this
  quantization into two files).
- Tokenizer from `Qwen/Qwen2.5-7B-Instruct`.
- No benchmark fine-tuning and no code-specialization.

## Why Q4 and not FP16

The deployment comparison is Q4_K_M, so the generalist is also run at Q4_K_M.
This is a cost/quality reference for the laptop profile, not a controlled
tokenizer/template comparison with the Q4 SLM runs. It does not change routing.

## Files

- `kaggle/qwen7b_generalist/`: generator, notebook, metadata and runbook.
- `generalist_baseline.md` and `generalist_baseline.json`: aggregate report
  (written after the Kaggle run; raw generations stay on Kaggle).

## Report builder

```powershell
python slm-engineering/01_benchmark/harness/scripts/build_generalist_baseline_report.py `
  --generalist-json "$env:TEMP\baseline_generalist_summary.json" `
  --reference-json slm-engineering/01_benchmark/current/quantization/q4_eval_summary.json `
  --output-json slm-engineering/01_benchmark/current/baseline_generalist/generalist_baseline.json `
  --output-md slm-engineering/01_benchmark/current/baseline_generalist/generalist_baseline.md
```

The builder copies only aggregate summaries. It checks the expected 670 rows and
flags missing rows or generation errors.
