# Generalist baseline — Qwen2.5-7B-Instruct Q4_K_M

**Status: complete.** Full six-task comparison between a larger general-purpose model and the routed Q4_K_M SLM profiles. This is a cost/quality reference, not a routing candidate. Raw generations and private tests are not committed.

Generated: `2026-12-03T21:24:17.718017+00:00`

## Setup

- Generalist: `Qwen2.5-7B-Instruct`, Q4_K_M GGUF, canonical prompts, all six tasks.
- Reference: routed Q4_K_M deployment — 3B base for `code_generation`, `bug_detection`, `code_completion`; 1.5B SFT v3 for `code_refactoring`, `code_explanation`, `unit_test_generation`.
- Same private tests and isolated sandbox; greedy decoding.
- Both sides are Q4_K_M, but tokenizers and chat templates differ; token counts and latency are not perfectly matched.

## Primary metrics

Δ = generalist − SLM reference. Positive quality Δ means the generalist is better; positive latency Δ means the generalist is slower.

| Task | n | SLM | Generalist | Quality Δ (gen − SLM) | SLM latency s | Generalist latency s | Latency Δ s (gen − SLM) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `code_generation` | 242 | 0.7355 | 0.7107 | -0.0248 | 1.574 | 2.728 | 1.154 |
| `bug_detection` | 100 | 0.4949 | 0.5408 | 0.0459 | 0.971 | 1.219 | 0.248 |
| `code_completion` | 83 | 0.3012 | 0.2169 | -0.0843 | 0.199 | 0.359 | 0.159 |
| `code_refactoring` | 60 | 0.9833 | 0.0000 | -0.9833 | 0.609 | 1.550 | 0.941 |
| `code_explanation` | 100 | 1.0000 | 1.0000 | 0.0000 | 0.512 | 1.879 | 1.367 |
| `unit_test_generation` | 85 | 0.5059 | 0.1647 | -0.3412 | 0.752 | 6.530 | 5.778 |

## Secondary metrics

The primary metric is not sufficient for every task. These stored signals show where the headline number hides a different trade-off.

| Task | Metric | SLM | Generalist | Δ (gen − SLM) |
|---|---|---:|---:|---:|
| `code_generation` | compile rate | 0.9959 | 0.9959 | 0.0000 |
| `bug_detection` | F1 | 0.5614 | 0.5946 | 0.0332 |
| `bug_detection` | precision | 0.5000 | 0.5323 | 0.0323 |
| `bug_detection` | recall | 0.6400 | 0.6735 | 0.0335 |
| `bug_detection` | parse rate | 0.9900 | 0.9800 | -0.0100 |
| `code_completion` | edit similarity | 0.6736 | 0.5743 | -0.0993 |
| `code_refactoring` | compile rate | 1.0000 | 0.0000 | -1.0000 |
| `code_refactoring` | changed rate | 1.0000 | 1.0000 | 0.0000 |
| `code_explanation` | ROUGE-L | 0.2123 | 0.1699 | -0.0424 |
| `code_explanation` | headings OK | 1.0000 | 1.0000 | 0.0000 |
| `unit_test_generation` | valid suite | 0.5647 | 0.1647 | -0.4000 |
| `unit_test_generation` | mutation kill (aggregate) | 0.9083 | 1.0000 | 0.0917 |
| `unit_test_generation` | syntax OK | 0.9882 | 0.9176 | -0.0706 |
| `unit_test_generation` | tests per output | 1.0000 | 6.8706 | 5.8706 |

## Reading the result

- The generalist is not a routing candidate for the laptop: it is a 7B model, 1.25×–3.7× slower on five tasks and about 8.7× slower on `unit_test_generation` (it writes far more tests), and it does not win the deployment-relevant tasks overall.
- The SLM reference wins `code_generation`, `code_completion` and `unit_test_generation`, and wins `code_explanation` on ROUGE-L. The generalist wins `bug_detection` accuracy by 4.6 points, but both models are close to chance on that binary task.
- `code_explanation` heading compliance is saturated at 1.0 for both; ROUGE-L is the more informative stored signal.
- `code_completion` exact match is sparse; edit similarity is the secondary signal. The SLM also wins there.
- Refactoring pass@1 measures behaviour preservation, not refactoring quality; a no-op can pass.
- The result does not change the existing routing by itself. Any routing change needs a separate decision and a deployment check.

## Refactoring format caveat

The generalist's `code_refactoring` score is `0.0` (0/60), but this is not a pure code-reasoning result. Manual inspection of the raw outputs for this run found that all 60 responses appended a `### Changes` section inside the code fence; only 8/60 closed the fence, and only 8/60 parsed after removing the prose. The canonical prompt asks for code only, so this is a real output-contract failure, but it means the score is dominated by format non-compliance. It does not justify claiming the generalist cannot refactor; it does justify not deploying it behind a code-only interface without output parsing or a retry.

## Limitations

- One greedy sample per example; no sampling variance.
- Kaggle T4 GPU numbers are not laptop CPU latency.
- The generalist and SLM use different tokenizers/chat templates, so token-level cost is not a controlled comparison.
- `bug_detection` accuracy is near chance for both models; treat the generalist's +4.6-point lead as weak evidence, not a robust win.
- The refactoring score is affected by output-format non-compliance; see the caveat above.
- Raw outputs and private test data remain outside the repository.
