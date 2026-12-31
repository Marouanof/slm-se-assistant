# Benchmark harness — current

This directory contains the reproducible prompt, data-preparation, sandbox and
aggregation layer for the six-task SLM benchmark. It contains **no model
weights, adapters, checkpoints, benchmark datasets or private tests**.

The canonical current results are in [`../current/`](../current/). Start with
[`../current/final_report.md`](../current/final_report.md) and
[`../current/execution_eval_results.md`](../current/execution_eval_results.md).

## Layout

```text
harness/
  configs/       Baseline generation configuration
  prompts/       Six prompt templates, prompt_registry.py and concise candidates
  scripts/       Data preparation, sandbox, evaluation and aggregation
  notebooks/     Canonical baseline Kaggle notebook
  reports/       Protocol and sandbox reports
  docs/          Kaggle setup and result download/merge notes
  datasets/      Local/private only; ignored by Git
```

## Current evaluation path

- Prompts: `prompts/prompt_registry.py`
- Concise prompt candidates: `prompts/prompt_variants.py`
- Prompt/token audit: `scripts/audit_prompts.py`
- Prompt A/B pilot: `scripts/ab_prompts.py`
- Isolated execution: `scripts/sandbox_runner.py`
- Replay of saved outputs: `scripts/eval_saved_outputs.py`
- Unit-test line coverage: `scripts/eval_unit_test_coverage.py`
- Coverage report: `scripts/build_coverage_report.py`
- Static output security scan: `scripts/scan_outputs_security.py`
- Adversarial prompt smoke test: `scripts/eval_security_prompts.py`
- Security report builder: `scripts/build_security_report.py`
- Security prompts and review labels: `security/`
- Multi-run comparison: `scripts/compare_runs.py`
- Baseline aggregation: `scripts/aggregate_baseline.py`
- SFT v3 data builder: `scripts/build_sft_v3.py`

Execution tasks are scored in a fresh `python -I` subprocess with resource
limits, a wall-clock timeout and a static pre-check rejecting dangerous imports
and calls. The Kaggle evaluations reported `sandbox_subprocess`; results are
not static-only.

## Local commands

Run from the repository root:

```powershell
python slm-engineering/01_benchmark/harness/scripts/compare_runs.py --help
python slm-engineering/01_benchmark/harness/scripts/eval_saved_outputs.py --help
python slm-engineering/01_benchmark/harness/scripts/eval_unit_test_coverage.py --help
python slm-engineering/01_benchmark/harness/scripts/build_coverage_report.py --help
python slm-engineering/01_benchmark/harness/scripts/scan_outputs_security.py --help
python slm-engineering/01_benchmark/harness/scripts/eval_security_prompts.py --help
python slm-engineering/01_benchmark/harness/scripts/build_security_report.py --help
python slm-engineering/01_benchmark/harness/scripts/audit_prompts.py --help
python slm-engineering/01_benchmark/harness/scripts/ab_prompts.py --help
python slm-engineering/01_benchmark/harness/scripts/sandbox_runner.py --help
```

Data preparation and Kaggle packaging require the private benchmark data,
which is not committed. See `docs/KAGGLE_SETUP.md` and
`docs/RESULTS_DOWNLOAD_AND_MERGE.md`.

## Historical notes

`docs/KAGGLE_SETUP.md`, `reports/baseline_protocol.md` and
`reports/kaggle_mcp_inspection.md` describe the earlier Mission 02.2 baseline
setup. They are kept for reproducibility. Any statement there that generated
code is “never executed” or marked `skipped` is historical and does not apply
to the current execution-based evaluation.

## Fairness guarantees

- The same JSONL rows and order are used for every model.
- The same instruction text and decoding budget are used for every model.
- Model-specific chat templates are applied only at the tokenizer boundary.
- Private references, tests and mutants are never in the prompt-safe splits.
- The sandbox and metric code are shared by all current runs.
