# SLM software-engineering assistant — SLM research

This repository contains the SLM part of the project: the six-task benchmark,
prompts, Kaggle notebooks, SFT v3 reports and the final routing recommendation.
Backend, frontend, infrastructure, agents and DevOps are outside this scope.

**Current version: SFT v3 (2026-12-03).** The full 670-example prompt A/B and
the Qwen2.5-7B generalist baseline are complete; neither changes the canonical
prompts or the routing. The current reports and notebook sources are under
[`research/01_benchmark/current/`](research/01_benchmark/current/). That
directory is the canonical source of truth.

## Ownership

| Area | Owner |
|---|---|
| SLM models, fine-tuning, benchmark, quantization, evaluation and reporting | SLM Owner |
| Backend, frontend, infrastructure, agents/MCP, CI-CD and deployment | Application Owner |

## Current routing

| Task | Model |
|---|---|
| `code_generation` | Qwen2.5-Coder-3B base |
| `bug_detection` | Qwen2.5-Coder-3B base |
| `code_refactoring` | Qwen2.5-Coder-1.5B SFT v3 |
| `code_explanation` | Qwen2.5-Coder-1.5B SFT v3 |
| `unit_test_generation` | Qwen2.5-Coder-1.5B SFT v3 |
| `code_completion` | Phi-4-mini base |

Optional quality upgrade: Qwen2.5-Coder-3B SFT v3 for
`unit_test_generation` only.

Phi-4-mini SFT v3 is documented as a negative result and is not deployed. Its
explanation gain is not statistically robust, and it regresses on code
generation, unit tests and completion.

## Key documents

- [Current results index](research/01_benchmark/current/README.md)
- [Consolidated final report](research/01_benchmark/current/final_report.md)
- [Execution-based metrics and final routing](research/01_benchmark/current/execution_eval_results.md)
- [Seven-model comparison](research/01_benchmark/current/comparison_sft_v3_all_models.md)
- [SFT v3 data card](research/01_benchmark/current/sft_v3_data_card.md)
- [Ollama quantization package](research/01_benchmark/current/quantization/README.md)
- [Security audit and threat model](research/01_benchmark/current/security/security_report.md)
- [Code-quality profiles (AST + Ruff)](research/01_benchmark/current/quality/README.md)
- [Error-rate proxy](research/01_benchmark/current/errors/README.md)
- [Local CPU TTFT/throughput profile](research/01_benchmark/current/performance/README.md)
- [Full 670-example prompt A/B](research/01_benchmark/current/optimization/prompt_ab_full.md)
- [Qwen2.5-7B generalist baseline](research/01_benchmark/current/baseline_generalist/generalist_baseline.md)
- [Guarded 5-minute CPU demo](research/01_benchmark/current/demo/README.md)
- [Handoff: delivered artifacts, access and open items](HANDOFF.md)
- [Manual private transfer runbook](HANDOFF_TRANSFER.md)
- [SLM scope and CDC status](SLM_SCOPE.md)

## Repository layout

```text
research/01_benchmark/
  current/            Current SFT v3 reports, metrics, notebooks, quantization and demo
  harness/            Prompts, data preparation, sandbox and aggregation
  results/            Small baseline result artefacts
  kaggle_runs/        Baseline Kaggle notebooks
SLM_SCOPE.md          SLM scope, status and CDC gaps
```

Historical v1/v2 documents and notebooks are **not published here**. They are
kept in a local archive outside the Git repository, and older commits remain in
Git history. Do not use them for the final routing.

## Reproduce the evaluation

All GPU work ran on Kaggle T4. Local work is limited to data preparation,
aggregation, sandbox replay and reporting.

```powershell
# Local replay of saved outputs (CPU only)
python research/01_benchmark/harness/scripts/compare_runs.py --help

# Sandbox execution backend
python research/01_benchmark/harness/scripts/sandbox_runner.py --help
```

The canonical prompts are in
`research/01_benchmark/harness/prompts/prompt_registry.py`. The current
notebooks are under `research/01_benchmark/current/notebooks/`.

## Data and safety

This public repository must never contain:

- benchmark datasets, private tests or hidden references;
- model weights, adapters, checkpoints or training ZIPs;
- notebook outputs or large result archives;
- secrets, tokens or credentials.

The benchmark has 670 examples. A single example can move a task score by
roughly 0.4–1.7 points. Public-benchmark contamination is possible, the leakage
audit is exact-match only, and the explanation metric is a ROUGE-L proxy. Treat
the results as reliable for large gaps and default routing, not for definitive
small-gap rankings.

## Status

SFT v3 training, six-task evaluation, Q4_K_M and Q8_0 quantization evaluations,
targeted pass@k, unit-test line and branch coverage, the security audit v1
(extended static scan, adversarial prompt smoke test, threat model and a regex
output filter), a full 670-example prompt A/B, a Qwen2.5-7B generalist baseline,
a guarded CPU demo with mock-server API contract tests, a reference integration
client, a local TTFT/throughput/memory profile, a repeated p50/p95/RSS and
compute-cost campaign, a static code-quality profile and a Ruff/reference
comparison, and an error-rate proxy are complete. No canonical prompt was
adopted. Q4_K_M remains the CPU deployment quantization; Q8_0 was evaluated as
a size/quality reference. Branch coverage outside unit tests,
batching/concurrent serving, a controlled KV-cache test, energy, the remaining
full-cost measurements and the final app-integrated demo remain. The CDC
deadline is 01/01/2027. See `SLM_SCOPE.md` and the final report for the
remaining gaps.
