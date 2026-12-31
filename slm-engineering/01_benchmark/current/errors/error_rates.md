# Error-rate proxy (Q4_K_M)

**Status:** descriptive profile of the saved Q4_K_M outputs. This is not a hallucination detector and not a new benchmark run.

## Definition

- **Format error**: the output was unusable (empty output, compile or syntax failure, invalid JSON, missing required headings).
- **Task failure**: the output was usable but did not satisfy the task metric (pass@1, valid unit-test suite, exact match, bug-detection accuracy).
- These two rates are reported separately. They must not be summed into a single "hallucination score".

## Per-task summary

| Task | Label | n | Empty | Truncated | Format errors | Format error rate | Primary metric | Primary value | Task failure rate |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| `code_generation` | `qwen3_base_q4` | 242 | 0 | 0 | 1 | 0.41% | `pass@1` | 73.55% | 26.45% |
| `code_refactoring` | `qwen15_sft_v3_q4` | 60 | 0 | 0 | 0 | 0.00% | `pass@1` | 98.33% | 1.67% |
| `unit_test_generation` | `qwen15_sft_v3_q4` | 85 | 0 | 0 | 1 | 1.18% | `valid_suite` | 56.47% | 43.53% |
| `bug_detection` | `qwen3_base_q4` | 100 | 0 | 0 | 1 | 1.00% | `accuracy` | 49.00% | 51.00% |
| `code_completion` | `qwen3_base_q4` | 83 | 0 | 0 | 0 | 0.00% | `exact_match` | 30.12% | 69.88% |
| `code_explanation` | `qwen15_sft_v3_q4` | 100 | 0 | 0 | 0 | 0.00% | `headings_ok` | 100.00% | — |
| **all** | — | 670 | — | — | 3 | 0.45% | — | — | 37.02% |

The pooled task-failure rate covers the 570 examples with a binary primary metric; `code_explanation` is excluded because ROUGE-L has no binary failure threshold.

## Execution reasons

| Task | Label | Reasons |
|---|---|---|
| `code_generation` | `qwen3_base_q4` | `ok`=240, `syntax_error`=1, `forbidden_call:eval`=1 |
| `code_refactoring` | `qwen15_sft_v3_q4` | `ok`=59, `forbidden_call:compile`=1 |
| `unit_test_generation` | `qwen15_sft_v3_q4` | `ok`=84, `syntax_error`=1 |

## Bug detection

| Label | n | Parse OK | Classification error | TP | FP | FN | TN | Pred true | Truth true |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `qwen3_base_q4` | 100 | 99.00% | 50.00% | 32 | 32 | 18 | 17 | 64.00% | 50.00% |

## Completion and explanation

| Task | Label | n | Exact match | Edit similarity | Headings OK | ROUGE-L |
|---|---|---:|---:|---:|---:|---:|
| `code_completion` | `qwen3_base_q4` | 83 | 30.12% | 0.6736 | — | — |
| `code_explanation` | `qwen15_sft_v3_q4` | 100 | — | — | 100.00% | 0.2123 |

## Limitations

- This is a proxy built from existing evaluator signals, not a hallucination classifier.
- Task failure rates are task-specific and not comparable across tasks.
- The explanation task has no binary failure threshold; only heading compliance and ROUGE-L are reported.
- Only Q4_K_M outputs were available locally. FP16 and other models are not included in this table.
- Raw outputs are not committed; the aggregates are reproducible from the Kaggle result JSONL files.

