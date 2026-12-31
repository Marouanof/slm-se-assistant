# Qwen2.5-7B-Instruct generalist baseline

Full six-task baseline for a larger **general-purpose** model:

- `Qwen2.5-7B-Instruct`, Q4_K_M GGUF (single-file bartowski quantization);
- same canonical prompts, private tests and isolated sandbox as the deployment
  runs;
- one model loaded on one T4;
- not fine-tuned on the benchmark and not code-specialized.

The baseline is a cost/quality reference, not a routing candidate. It uses Q4
quantization, so compare it with the Q4 SLM runs rather than the FP16 runs.

## Generate

```powershell
python slm-engineering/01_benchmark/current/baseline_generalist/kaggle/qwen7b_generalist/gen_notebook.py
```

## Push and run

```powershell
kaggle kernels push -p slm-engineering/01_benchmark/current/baseline_generalist/kaggle/qwen7b_generalist -t 43200
kaggle kernels status merouanefaik/qwen7b-generalist-baseline
```

Prerequisite: private benchmark dataset
`merouanefaik/slm-benchmark-baseline`. No SFT kernel source is attached. Do not
commit the output ZIP or raw generations.

## Outputs

The notebook writes the standard full-run summary and per-task JSONL files under
`results/baseline_generalist/`. Only aggregate metrics should be copied into the
public report.
