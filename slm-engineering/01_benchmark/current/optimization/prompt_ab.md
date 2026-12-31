# Prompt A/B pilot: current vs concise

Small local A/B of the canonical prompts and the concise variants. It measures tokens, latency and a guardrail quality metric on a tiny sample. It is not a full 670-example evaluation and does not replace it.

Settings: `num_ctx=4096`, `num_thread=2`, `keep_alive=30s`, `min_free_gb=3.0`, sample=3 random + 0 largest per task.

Models: `code_generation`=`slm-qwen3-base:q4_k_m`; `bug_detection`=`slm-qwen3-base:q4_k_m`; `code_completion`=`slm-qwen3-base:q4_k_m`; `code_refactoring`=`slm-qwen15-sft-v3:q4_k_m`; `code_explanation`=`slm-qwen15-sft-v3:q4_k_m`; `unit_test_generation`=`slm-qwen15-sft-v3:q4_k_m`.

## Results

| Task | Variant | n | Errors | Prompt tokens | Output tokens | Latency s | Tokens/s | Quality |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `code_generation` | `current` | 3 | 0 | 144.6667 | 98.3333 | 29.3313 | 5.2272 | pass@1=1.0 |
| `code_generation` | `concise` | 3 | 0 | 127.6667 | 101 | 28.561 | 5.1429 | pass@1=1.0 |
| `bug_detection` | `current` | 3 | 0 | 250.6667 | 95.6667 | 34.6553 | 4.6343 | acc=0.3333, F1=0.5, parse=1.0 |
| `bug_detection` | `concise` | 3 | 0 | 178.6667 | 69 | 24.7667 | 4.8274 | acc=0.3333, F1=0.5, parse=1.0 |
| `code_completion` | `current` | 3 | 0 | 109 | 33.3333 | 12.08 | 5.3406 | exact=0.0, sim=0.4049 |
| `code_completion` | `concise` | 3 | 0 | 68 | 28.3333 | 8.7063 | 5.3596 | exact=0.0, sim=0.2554 |
| `code_refactoring` | `current` | 3 | 0 | 184.3333 | 62.3333 | 12.3947 | 8.5921 | pass@1=1.0 |
| `code_refactoring` | `concise` | 3 | 0 | 129.3333 | 63 | 10.3267 | 9.0615 | pass@1=1.0 |
| `code_explanation` | `current` | 3 | 0 | 346 | 58.6667 | 18.2603 | 9.0563 | headings=1.0, chars=243.6667 |
| `code_explanation` | `concise` | 3 | 0 | 288 | 84 | 19.58 | 8.8468 | headings=1.0, chars=356.6667 |
| `unit_test_generation` | `current` | 3 | 0 | 209.3333 | 216.6667 | 31.1947 | 8.8667 | valid=0.3333, valid+kill=0.3333, kill=1.0 |
| `unit_test_generation` | `concise` | 3 | 0 | 127.3333 | 86.3333 | 12.8007 | 9.3766 | valid=1.0, valid+kill=1.0, kill=1.0 |

## Delta and decision

Negative prompt-token and latency deltas mean the concise variant is cheaper. A negative quality delta is a regression.

| Task | Prompt token delta | Output token delta | Latency delta s | Template char delta | Quality delta | Decision |
|---|---:|---:|---:|---:|---:|---|
| `code_generation` | -17.0 | 2.7 | -0.77 | 111 | 0.0 | candidate_pilot |
| `bug_detection` | -72.0 | -26.7 | -9.889 | 316 | 0.0 | candidate_pilot |
| `code_completion` | -41 | -5.0 | -3.374 | 222 | -0.0747 | reject_quality_drop |
| `code_refactoring` | -55.0 | 0.7 | -2.068 | 304 | 0.0 | candidate_pilot |
| `code_explanation` | -58 | 25.3 | 1.32 | 307 | 0.0 | reject_cost_increase |
| `unit_test_generation` | -82.0 | -130.3 | -18.394 | 411 | 0.6667 | candidate_pilot |

## Key findings

- `code_generation`: template chars 387 -> 276 (saved 111); prompt token delta -17.0, output token delta 2.7, latency delta -0.77 s, quality delta 0.0; decision `candidate_pilot`.
- `bug_detection`: template chars 694 -> 378 (saved 316); prompt token delta -72.0, output token delta -26.7, latency delta -9.889 s, quality delta 0.0; decision `candidate_pilot`.
- `code_completion`: template chars 475 -> 253 (saved 222); prompt token delta -41, output token delta -5.0, latency delta -3.374 s, quality delta -0.0747; decision `reject_quality_drop`.
- `code_refactoring`: template chars 663 -> 359 (saved 304); prompt token delta -55.0, output token delta 0.7, latency delta -2.068 s, quality delta 0.0; decision `candidate_pilot`.
- `code_explanation`: template chars 641 -> 334 (saved 307); prompt token delta -58, output token delta 25.3, latency delta 1.32 s, quality delta 0.0; decision `reject_cost_increase`.
- `unit_test_generation`: template chars 776 -> 365 (saved 411); prompt token delta -82.0, output token delta -130.3, latency delta -18.394 s, quality delta 0.6667; decision `candidate_pilot`.

## Limitations

- The sample is tiny and has high variance. A positive or negative delta is a signal for a larger run, not a final quality claim.
- Quality is measured with the existing task-specific checks. `code_explanation` uses heading compliance and length, not semantic correctness; ROUGE-L is not used as a quality verdict.
- For `code_completion`, the decision value is the mean of exact match and edit similarity because exact match is too sparse on three examples.
- `reject_cost_increase` means the concise variant increased output tokens by more than 10% even if the prompt got shorter.
- `code_generation` and `code_refactoring` have pass@1=1.0 for both variants on this sample, so their quality check has no headroom; the candidate label is a cost signal, not evidence of equal full-set quality.
- `bug_detection` has accuracy 0.333 and F1 0.5 for both variants; the three-example check cannot distinguish their quality.
- `unit_test_generation` is the clearest candidate: the concise prompt uses fewer prompt/output tokens and fixes two of three failing suites on this sample, but n=3 is still tiny.
- Raw generations are kept in a temporary JSONL file and are not committed, because they may contain private benchmark input.
- The local CPU is a 2-core/4-thread AMD Ryzen 3 3250U. Latency is not comparable with the Kaggle T4 numbers.

## Recommendation

Do not change the canonical prompts from this pilot alone. Use the token deltas to choose which tasks deserve a larger A/B; keep the current prompt wherever the quality or cost guardrail drops. A `candidate_pilot` label is not an adoption decision.
