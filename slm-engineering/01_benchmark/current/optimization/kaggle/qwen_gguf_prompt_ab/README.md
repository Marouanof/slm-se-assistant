# Full prompt A/B on Kaggle T4

This kernel compares the canonical prompts with the concise candidates on the
same routed Q4_K_M deployment models and all 670 test examples.

- 3B base: `code_generation`, `bug_detection`, `code_completion`.
- 1.5B SFT v3: `code_refactoring`, `code_explanation`, `unit_test_generation`.
- Both variants use the same seed, generation settings, private tests and
  isolated sandbox.
- Results are joined by example id for paired deltas and a percentile bootstrap
  95% confidence interval.
- Raw generations and the Kaggle ZIP are not committed. Only the aggregate
  summary goes to `slm-engineering/01_benchmark/current/optimization/`.

## Generate the notebook

```powershell
python slm-engineering/01_benchmark/current/optimization/kaggle/qwen_gguf_prompt_ab/gen_notebook.py
```

The generator reads the Q4 evaluation notebook and replaces the prompt and main
loop cells. It does not modify the canonical prompt registry.

## Push and run

```powershell
kaggle kernels push -p slm-engineering/01_benchmark/current/optimization/kaggle/qwen_gguf_prompt_ab -t 43200
kaggle kernels status merouanefaik/qwen-gguf-prompt-ab
```

Prerequisites: private benchmark dataset `merouanefaik/slm-benchmark-baseline`
and kernel source `merouanefaik/qwen15-sft-v3-gguf`. Do not commit the output
ZIP or raw generations.

## Outputs

- `results/optimization/prompt_ab_full_summary.json`
- `results/optimization/prompt_ab_full_summary.csv`

The summary includes per-variant metrics, paired quality deltas, bootstrap
confidence intervals and token/latency deltas. A local report builder turns the
JSON into `optimization/prompt_ab_full.md`.
