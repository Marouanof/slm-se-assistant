# Prompt and token audit

Cheap audit of the six benchmark prompts. Token counts come from a small deterministic Ollama sample per task; full-run token and latency means come from the existing Q4_K_M evaluation. No model was fine-tuned and no test input or model output is reproduced here.

Sample: 2 random plus 1 largest-input examples per task, seed 42. Ollama endpoint: `http://127.0.0.1:11434/api/chat`.

Safety settings for the local run:

- `num_ctx=4096`, `num_thread=2`, `num_predict=1`.
- `keep_alive=30s`, unload between tasks=`True`, pause `1.0` s, timeout `300` s.
- Abort if free physical memory drops below `3.0` GB.

## Task summary

| Task | Model | Prompt tokens (sample) | System+template | User content | Instruction share | Local prompt ms (mean) | Local prompt ms (p95) | Q4 input (Kaggle) | Q4 output (Kaggle) | Q4 latency s (Kaggle) | Q4 tok/s (Kaggle) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `code_generation` | `slm-qwen3-base:q4_k_m` | 239.3 | 49 | 190.3 | 20.5% | 15642.3 | 37070 | 180.5702 | 127.1942 | 1.5743 | 80.6938 |
| `bug_detection` | `slm-qwen3-base:q4_k_m` | 247 | 56 | 191 | 22.7% | 7440 | 11419 | 674.35 | 62.12 | 0.9711 | 64.5826 |
| `code_completion` | `slm-qwen3-base:q4_k_m` | 150.7 | 49 | 101.7 | 32.5% | 6232.7 | 11586 | 130.2289 | 14.6265 | 0.1994 | 69.9749 |
| `code_refactoring` | `slm-qwen15-sft-v3:q4_k_m` | 236.3 | 52 | 184.3 | 22.0% | 5480.7 | 8688 | 202.9 | 80.0667 | 0.6089 | 132.396 |
| `code_explanation` | `slm-qwen15-sft-v3:q4_k_m` | 411 | 58 | 353 | 14.1% | 12358.3 | 17850 | 273.73 | 64.97 | 0.5122 | 125.8394 |
| `unit_test_generation` | `slm-qwen15-sft-v3:q4_k_m` | 279.3 | 59 | 220.3 | 21.1% | 6492 | 14552 | 222.6941 | 94.1882 | 0.7518 | 124.932 |

The local prompt-eval times are CPU-only Ollama measurements and are not comparable with the Kaggle T4 latency column. The Kaggle columns come from the existing full Q4_K_M run.

## Character statistics

| Task | System chars | User chars (mean) | User chars (p95) | User chars (max) |
|---|---:|---:|---:|---:|
| `code_generation` | 200 | 527.2 | 989 | 1540 |
| `bug_detection` | 214 | 2204.2 | 6136 | 12539 |
| `code_completion` | 183 | 365.3 | 514 | 788 |
| `code_refactoring` | 226 | 652.2 | 795 | 1087 |
| `code_explanation` | 223 | 1007.3 | 2279 | 2750 |
| `unit_test_generation` | 243 | 739.3 | 959 | 1187 |

## Observations

- `code_generation`: system+template is about 20.5% of the sampled prompt (49 tokens).
- `code_generation`: output/input token ratio is 0.70 (127.2 output vs 180.6 input on the full Q4 run).
- `code_generation`: full Q4 run reports `input_truncated=0`.
- `bug_detection`: system+template is about 22.7% of the sampled prompt (56 tokens).
- `bug_detection`: output/input token ratio is 0.09 (62.1 output vs 674.4 input on the full Q4 run).
- `bug_detection`: full Q4 run reports `input_truncated=0`.
- `code_completion`: system+template is about 32.5% of the sampled prompt (49 tokens).
- `code_completion`: output/input token ratio is 0.11 (14.6 output vs 130.2 input on the full Q4 run).
- `code_completion`: full Q4 run reports `input_truncated=0`.
- `code_refactoring`: system+template is about 22.0% of the sampled prompt (52 tokens).
- `code_refactoring`: output/input token ratio is 0.39 (80.1 output vs 202.9 input on the full Q4 run).
- `code_refactoring`: full Q4 run reports `input_truncated=0`.
- `code_explanation`: system+template is about 14.1% of the sampled prompt (58 tokens).
- `code_explanation`: output/input token ratio is 0.24 (65.0 output vs 273.7 input on the full Q4 run).
- `code_explanation`: full Q4 run reports `input_truncated=0`.
- `unit_test_generation`: system+template is about 21.1% of the sampled prompt (59 tokens).
- `unit_test_generation`: output/input token ratio is 0.42 (94.2 output vs 222.7 input on the full Q4 run).
- `unit_test_generation`: full Q4 run reports `input_truncated=0`.
- Full-dataset maximum user input is 12539 characters; the largest successfully measured prompt is 573 tokens. This audit used `num_ctx=4096`. The full Q4 run used 8192 and reports zero truncated inputs; if 4096 is kept, verify the longest prompt explicitly.
- Local Ollama prompt-eval latency is CPU-only and much higher than the Kaggle T4 latency; use it for deployment planning, not as a quality metric.
- 1 call(s) timed out; the largest prompt may be missing from the sample, so the reported maximum is a lower bound.
- Minimum free physical memory observed before a call was 9.14 GB; the guard threshold was 3.0 GB.

## Limitations

- The Ollama token count uses the deployed chat template and Q4_K_M models; it is not a tokenizer-only count.
- The sample is small. It is enough to locate expensive tasks, not to estimate pass@1 changes.
- Existing full-run means come from the Kaggle Q4 evaluation and are shown for context; they are not recomputed here.
- Token reduction is not a quality result. A 3-example/task pilot A/B is in `optimization/prompt_ab.md`; a larger A/B is still required before adopting a variant.

## Next experiments

1. The concise variants were compared in a 3-example/task pilot (`optimization/prompt_ab.md`). Run a larger stratified A/B before adopting any variant.
2. Test `num_ctx` 2048 and 8192 against the 4096 used here to measure latency and memory effects; the observed prompts are far below 8192 tokens.
3. Test output-length constraints on tasks with high output-token means, especially `code_generation` and `unit_test_generation`.
