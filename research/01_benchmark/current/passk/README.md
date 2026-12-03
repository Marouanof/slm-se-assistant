# Targeted pass@k

Status: Kaggle T4 kernel `merouanefaik/qwen-gguf-passk` is running (version 1).
Results are not yet available.

## Scope

Pass@k is measured only on the two execution tasks where it is meaningful and
affordable:

| task | model | n | samples | k |
|---|---|---:|---:|---:|
| `code_generation` | Qwen2.5-Coder-3B-Instruct Q4_K_M | 242 | 5 | 5 |
| `code_refactoring` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` Q4_K_M | 60 | 5 | 5 |

This is not a global pass@k over all six tasks.

## Method

- `n=5` samples per example, `temperature=0.2`, `top_p=0.95`, `top_k=40`,
  `max_new_tokens=512`, `seed=42+sample_idx`.
- Same private reference tests and isolated subprocess sandbox as the Q4_K_M
  evaluation.
- Sampled pass@1 is `mean(c/n)`; pass@5 is the unbiased estimator
  `1 - C(n-c,5)/C(n,5)`, equal to `1` iff at least one of five samples passes
  when `n=5`.
- Only complete examples (`n=5`) enter the pass@5 mean. Sampled pass@1 is not
  directly comparable with the greedy pass@1 in the main report.

## Files

- Kernel generator: `kaggle/qwen_gguf_passk/gen_notebook.py`.
- Notebook: `kaggle/qwen_gguf_passk/qwen-gguf-passk.ipynb`.
- Kaggle metadata: `kaggle/qwen_gguf_passk/kernel-metadata.json`.
- Aggregate results will be written to `passk_summary.json` and
  `passk_summary.md` in this directory after the run.

Raw generations and the exported ZIP stay outside git; only aggregates and the
notebook/scripts are committed.

## Reproduce

```powershell
python research/01_benchmark/current/passk/kaggle/qwen_gguf_passk/gen_notebook.py
kaggle kernels push -p research/01_benchmark/current/passk/kaggle/qwen_gguf_passk
kaggle kernels status merouanefaik/qwen-gguf-passk
kaggle kernels output merouanefaik/qwen-gguf-passk -p .\qwen_gguf_passk_out
```
