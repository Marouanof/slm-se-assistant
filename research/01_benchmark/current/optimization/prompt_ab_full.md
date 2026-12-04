# Full prompt A/B — current vs concise (Q4_K_M, Kaggle T4)

**Status: complete.** Full 670-example A/B on the routed Q4_K_M deployment models. The same examples, seed and generation settings were used for both variants. Raw generations are not committed; this report contains aggregates only. No canonical prompt was changed.

Generated: `2026-12-03T21:12:31.074566+00:00`

## Setup

- Models: 3B base Q4_K_M for `code_generation`, `bug_detection`, `code_completion`; 1.5B SFT v3 Q4_K_M for `code_refactoring`, `code_explanation`, `unit_test_generation`.
- Variants: canonical prompt (`current`) and concise candidate (`concise`).
- Generation: greedy, `max_new_tokens=512`, `num_ctx=8192`, same private tests and sandbox.
- The paired confidence interval is a percentile bootstrap over examples, 2,000 resamples.

## Per-variant quality

| Variant | Task | n | Errors | Prompt tokens | Output tokens | Latency s | Quality |
|---|---|---:|---:|---:|---:|---:|---|
| `current` | `code_generation` | 242 | 0 | 180.6 | 127.2 | 1.567 | pass@1=0.7355 |
| `current` | `bug_detection` | 100 | 0 | 674.4 | 62.1 | 0.957 | accuracy=0.4949 |
| `current` | `code_completion` | 83 | 0 | 130.2 | 14.6 | 0.197 | exact_match_rate=0.3012 |
| `concise` | `code_generation` | 242 | 0 | 163.6 | 139.1 | 1.711 | pass@1=0.7397 |
| `concise` | `bug_detection` | 100 | 0 | 602.4 | 50.1 | 0.807 | accuracy=0.4900 |
| `concise` | `code_completion` | 83 | 0 | 89.2 | 14.0 | 0.189 | exact_match_rate=0.2771 |
| `current` | `code_refactoring` | 60 | 0 | 202.9 | 80.1 | 0.600 | pass@1=0.9833 |
| `current` | `code_explanation` | 100 | 0 | 273.7 | 65.0 | 0.502 | headings_ok_rate=1.0000 |
| `current` | `unit_test_generation` | 85 | 0 | 222.7 | 94.2 | 0.728 | valid_and_kill_all_rate=0.5059 |
| `concise` | `code_refactoring` | 60 | 0 | 147.9 | 74.1 | 0.553 | pass@1=0.9667 |
| `concise` | `code_explanation` | 100 | 0 | 215.7 | 72.3 | 0.550 | headings_ok_rate=1.0000 |
| `concise` | `unit_test_generation` | 85 | 0 | 140.7 | 90.0 | 0.701 | valid_and_kill_all_rate=0.5529 |

## Paired deltas

Positive quality deltas favour the concise prompt. Negative token and latency deltas mean the concise prompt is cheaper. The confidence interval is on the paired quality delta.

| Task | n pairs | Prompt token Δ | Output token Δ | Latency Δ s | Quality delta (95% CI) | Decision |
|---|---:|---:|---:|---:|---|---|
| `code_generation` | 242 | -17.0 | 11.9 | 0.144 | pass@1 0.7355→0.7397 (Δ 0.0041, CI [-0.0207, 0.0331]) | `hold_small_token_saving` |
| `bug_detection` | 100 | -72.0 | -12.1 | -0.150 | accuracy 0.4900→0.4900 (Δ 0.0000, CI [-0.1300, 0.1300]) | `candidate_adopt` |
| `code_completion` | 83 | -41.0 | -0.6 | -0.008 | exact_match 0.3012→0.2771 (Δ -0.0241, CI [-0.0602, 0.0000]); edit_similarity 0.6736→0.6431 (Δ -0.0305, CI [-0.0685, 0.0031]) | `hold_small_quality_drop` |
| `code_refactoring` | 60 | -55.0 | -6.0 | -0.047 | pass@1 0.9833→0.9667 (Δ -0.0167, CI [-0.0500, 0.0000]) | `candidate_adopt` |
| `code_explanation` | 100 | -58.0 | 7.3 | 0.048 | headings_ok 1.0000→1.0000 (Δ 0.0000, CI [0.0000, 0.0000]); rouge_l 0.2123→0.1895 (Δ -0.0228, CI [-0.0335, -0.0129]) | `reject_output_cost_increase` |
| `unit_test_generation` | 85 | -82.0 | -4.2 | -0.027 | valid_and_kill_all 0.5059→0.5529 (Δ 0.0471, CI [-0.0235, 0.1176]); valid_suite 0.5647→0.6235 (Δ 0.0588, CI [-0.0235, 0.1412]) | `candidate_adopt` |

## Decision rule

- `reject_quality_regression`: primary quality delta below `-0.02` with a 95% CI entirely below zero.
- `reject_output_cost_increase` / `reject_latency_increase`: more than 10% more output tokens or latency.
- `candidate_adopt`: at least a 10% prompt-token reduction, no quality drop below `-0.02`, and no cost increase.
- `hold_*`: the evidence does not satisfy the adoption rule.

These are decision aids, not an automatic adoption. The canonical prompts remain frozen for the demo.

## Limitations

- One greedy sample per example; no sampling variance.
- The explanation primary metric (heading compliance) is saturated at `1.0` for both variants. The significant ROUGE-L drop on `code_explanation` is the stronger quality signal and argues against adoption even though the heading guardrail passes.
- `bug_detection` accuracy is near chance for both variants (`0.49`), and its paired CI is wide (`[-0.13, +0.13]`). Its `candidate_adopt` decision is therefore cost-only, not evidence of preserved quality.
- The completion exact-match metric is sparse; edit similarity is reported as a secondary signal.
- Refactoring pass@1 measures behaviour preservation, not refactoring quality; the model can return a no-op. The one-example drop is within noise.
- The output-token guard is conservative: it rejects a variant whose decode output grows even when prompt tokens fall. It is not a total-cost calculation; the per-task latency column is the measured check.
- The Kaggle T4 numbers are not laptop CPU latency.
- Raw generations and private test data remain outside the repository.
