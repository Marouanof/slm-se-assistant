# Targeted pass@k

Status: complete. Kaggle T4 kernel `merouanefaik/qwen-gguf-passk`, version 1,
finished with `0` generation errors and `1510/1510` samples. Runtime was about
47 minutes. Aggregates are in `passk_summary.json`, `passk_summary.csv` and
`passk_summary.md`.

## Scope

Pass@k is measured only on the two execution tasks where it is meaningful and
affordable:

| task | model | examples | samples | k |
|---|---|---:|---:|---:|
| `code_generation` | Qwen2.5-Coder-3B-Instruct Q4_K_M | 242 | 5 | 5 |
| `code_refactoring` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` Q4_K_M | 60 | 5 | 5 |

This is not a global pass@k over all six tasks.

## Results

| task | greedy pass@1 | sampled pass@1 | pass@5 | solved | samples | errors |
|---|---:|---:|---:|---:|---:|---:|
| `code_generation` | 0.7397 | 0.7322 | **0.7893** | 191/242 | 1210 | 0 |
| `code_refactoring` | 0.9833 | 0.9833 | **0.9833** | 59/60 | 300 | 0 |

`code_generation` gains `+4.96` points from pass@1 to pass@5, but 51 of 242
examples are never solved in five samples; the absolute pass@5 is still only
`78.9%`. The sampled pass@1 is not directly comparable with the greedy pass@1
because it uses non-zero temperature.

`code_refactoring` is at the ceiling: 59/60 examples pass and the remaining
example fails all five samples. Pass@k adds no signal beyond pass@1 for this
task. The unsolved example is `code_refactoring__mbpp_plus__759`; all five
samples use `re.compile`, which the static guard rejects as
`forbidden_call:compile`. This is a guard false positive, not a behavioural
failure, so `0.9833` is a lower bound for that example.

## Method

- `n=5` samples per example, `temperature=0.2`, `top_p=0.95`, `top_k=40`,
  `max_new_tokens=512`, `seed=42+sample_idx`.
- Same private reference tests and isolated `sandbox_subprocess` as the Q4_K_M
  evaluation; unsandboxed execution stays disabled.
- Sampled pass@1 is `mean(c/n)`; pass@5 is the unbiased estimator
  `1 - C(n-c,5)/C(n,5)`, equal to `1` iff at least one of five samples passes
  when `n=5`.
- Only complete examples (`n=5`) enter the pass@5 mean.

## Execution checks

| task | compile rate | executed rate | timed out | input truncated | input tokens | output tokens | latency | tokens/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `code_generation` | 0.9950 | 0.9909 | 0 | 0 | 180.6 | 127.0 | 1.52 s | 84.1 |
| `code_refactoring` | 1.0000 | 0.9833 | 0 | 0 | 202.9 | 80.2 | 0.57 s | 140.9 |

For `code_generation`, 1199/1210 samples executed cleanly, 6 had a syntax error
and 5 were blocked by the static `eval()` guard. For `code_refactoring`,
295/300 executed cleanly and 5 were blocked by the `compile` guard; those five
are the `re.compile` false positive described above. Latency and tokens/s are
Kaggle T4 measurements, not laptop CPU measurements.

## Provenance

- GPU: Tesla T4 (Kaggle). `llama-cpp-python 0.3.37`, llama.cpp GPU offload.
- 3B Q4_K_M SHA256:
  `724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7`.
- 1.5B SFT v3 Q4_K_M SHA256:
  `929417c61f01d1f0338a276528a05c90ade1b1cf7ad9889051f7f4e2d30b955f`.
- Test and private-test files are pinned by SHA256 in the Kaggle run metadata;
  those hashes and the raw metadata are not needed in git.

## Files

- Kernel generator: `kaggle/qwen_gguf_passk/gen_notebook.py`.
- Notebook: `kaggle/qwen_gguf_passk/qwen-gguf-passk.ipynb`.
- Kaggle metadata: `kaggle/qwen_gguf_passk/kernel-metadata.json`.
- Aggregates: `passk_summary.json`, `passk_summary.csv`, `passk_summary.md`.
- Reporting: `scripts/build_passk_report.py` and
  `scripts/ingest_kaggle_output.py`.

Raw generations and the exported ZIP stay outside git; only aggregates and the
notebook/scripts are committed. The full Kaggle output contains a ~2 GB model
cache; download only the aggregates with `--file-pattern passk_summary`.

## Limitations

- Sampled pass@1 is not directly comparable with greedy pass@1.
- The pass@5 mean covers complete examples only; there were no incomplete
  examples in this run.
- The run is targeted: `code_generation` and `code_refactoring` only.
- `code_refactoring` is effectively saturated; the pass@5 result is not evidence
  of broad refactoring robustness. Guard-blocked samples count as failures, and
  the `re.compile` false positive makes the score a lower bound.
- Raw generations and the Kaggle ZIP are not committed; only aggregate metrics
  are published.

## Reproduce

```powershell
python slm-engineering/01_benchmark/current/passk/kaggle/qwen_gguf_passk/gen_notebook.py
kaggle kernels push -p slm-engineering/01_benchmark/current/passk/kaggle/qwen_gguf_passk
kaggle kernels status merouanefaik/qwen-gguf-passk
kaggle kernels output merouanefaik/qwen-gguf-passk -p .\qwen_gguf_passk_agg --file-pattern passk_summary
python slm-engineering/01_benchmark/current/passk/scripts/ingest_kaggle_output.py .\qwen_gguf_passk_agg
```
