# Targeted pass@k (Kaggle T4)

This kernel measures pass@k only where the CDC needs it and where execution
scoring is meaningful:

| task | model | n | samples | k |
|---|---|---:|---:|---:|
| `code_generation` | Qwen2.5-Coder-3B-Instruct Q4_K_M | 242 | 5 | 5 |
| `code_refactoring` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` Q4_K_M | 60 | 5 | 5 |

It does **not** claim a global pass@k over all six tasks.

## Method

- Generate `n=5` samples per example with `temperature=0.2`, `top_p=0.95`,
  `top_k=40`, `max_new_tokens=512`, `seed=42+sample_idx`.
- Score every sample with the same private reference tests and isolated
  subprocess sandbox as the Q4_K_M evaluation.
- Report sampled pass@1 (`mean(c/n)`) and unbiased pass@5:
  `1 - C(n-c, 5) / C(n, 5)`, which is `1` iff at least one of five samples
  passes when `n=5`.
- Only complete examples (`n=5`) enter the pass@5 mean. Interrupted or failed
  samples are retried on resume.

Sampled pass@1 is **not** directly comparable with the greedy pass@1 in the main
report. The notebook records both so the difference is explicit.

## Reproduce

```powershell
python slm-engineering/01_benchmark/current/passk/kaggle/qwen_gguf_passk/gen_notebook.py
kaggle kernels push -p slm-engineering/01_benchmark/current/passk/kaggle/qwen_gguf_passk
kaggle kernels status merouanefaik/qwen-gguf-passk
kaggle kernels output merouanefaik/qwen-gguf-passk -p .\qwen_gguf_passk_out
```

The exported ZIP and raw generations stay outside git. Only aggregate summaries
and the scripts/notebook are committed.

## Runtime

The run is `242*5 + 60*5 = 1510` sampled generations plus sandbox scoring. It is
expected to fit in a Kaggle T4 session; the notebook checkpoints every sample and
can resume if the session stops.
