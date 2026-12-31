# SLM profile — benchmark, SFT v3, quantization and CPU deployment

> **Module owner and author:** FAIK Marouane (`@Marouanof`)<br>
> **Role:** Project Lead & SLM Engineer<br>
> **Module:** SLM engineering: benchmark, SFT v3, quantization, CPU deployment, security evaluation and routing<br>
> **Academic context:** Cycle Ingénieur LSI — FST Tanger, Université Abdelmalek Essaâdi — 2026–2027

<p align="center">
  <img src="../assets/slm-badges.svg" alt="Six tasks, 670 examples, Kaggle T4 training, Q4_K_M CPU deployment, Q8_0 reference, SFT v3 report">
</p>

<p align="center">
  <a href="../README.md">Global project report</a> ·
  <a href="../backend/PLATFORM_README.md">Platform</a> ·
  <a href="../frontend/README.md">Frontend</a>
</p>

This document covers the SLM part of the project: the six-task benchmark,
prompts, Kaggle notebooks, SFT v3 training and evaluation, quantization, CPU
deployment and the final routing recommendation.

The delivered CPU profile is a two-model Q4_K_M deployment:

- Qwen2.5-Coder-3B base for code generation, bug detection and completion;
- Qwen2.5-Coder-1.5B SFT v3 for refactoring, explanation and unit tests.

Q8_0 was evaluated on the same routing split as a quality/size reference and was
not selected: it is larger, slower and lower on the unit-test valid-suite rate.
Q4_K_M remains the deployment quantization.

The canonical reports and notebook sources are under
[`slm-engineering/01_benchmark/current/`](01_benchmark/current/). That
directory is the source of truth for the SLM results and the routing
recommendation.

## Research pipeline

```mermaid
flowchart LR
    D[Dataset v3<br/>3,872 train · 298 validation] --> S[SFT v3<br/>LoRA / QLoRA · Kaggle T4]
    B[Qwen2.5-Coder-3B base] --> F[FP16 reference models]
    S --> M[Qwen2.5-Coder-1.5B SFT v3]
    M --> F
    B --> Q4[Q4_K_M deployment pair]
    M --> Q4
    B --> Q8[Q8_0 quality / size reference]
    M --> Q8
    F --> E[Six-task benchmark<br/>670 examples]
    Q4 --> E
    Q8 --> E
    Q4 --> C[CPU profile<br/>Ollama + inference gateway]
```

The Q4_K_M deployment pair is evaluated inside the same benchmark protocol and
profiled on the CPU target.

## Deliverables (CDC)

| CDC deliverable | Artifact | Status |
|---|---|---|
| Models ready to use | Q4_K_M GGUFs, manifest, checksums, Modelfiles and verifier | Q4_K_M package verified; private Kaggle package; Q8_0 is a reference only |
| Evaluation report | [`final_report.md`](01_benchmark/current/final_report.md), [`quantized_report.md`](01_benchmark/current/quantization/quantized_report.md) and linked reports | Delivered |
| Reproducible benchmark | Harness, prompts, notebooks, scripts, reports and private data package with checksums | Delivered; private data and weights stay outside Git |
| Demo ≤ 5 min | [`demo/`](01_benchmark/current/demo/) and [`integration_client.py`](01_benchmark/current/demo/integration_client.py) | Delivered |

## Results at a glance

The full execution-based evaluation covers 670 examples with the same prompts,
private tests and isolated sandbox. The table compares the Q4_K_M deployment
profile with the FP16 reference on the same routed tasks.

| Task | Metric | FP16 | Q4_K_M | Delta |
|---|---|---:|---:|---:|
| `code_generation` | pass@1 | 0.7438 | 0.7355 | -0.0083 |
| `bug_detection` | F1 | 0.5470 | 0.5614 | +0.0144 |
| `code_completion` | exact match | 0.3253 | 0.3012 | -0.0241 |
| `code_refactoring` | pass@1 | 0.9833 | 0.9833 | 0.0000 |
| `code_explanation` | ROUGE-L | 0.2092 | 0.2123 | +0.0031 |
| `unit_test_generation` | valid + kill all | 0.4824 | 0.5059 | +0.0235 |

<p align="center">
  <img src="../assets/slm-quantization-gap.svg" alt="Bar chart of absolute gap vs FP16 across six tasks: code generation 0.0083, bug detection 0.0144, code completion 0.0241, code refactoring 0.0000, code explanation 0.0031, unit test generation 0.0235" width="900">
</p>

Q4_K_M is within noise of FP16. The only negative primary deltas are
`code_generation` and `code_completion` (two examples each); bug detection,
explanation and unit tests are equal or slightly better. The routed benchmark
default is unchanged.

Other measured results:

- **Q8_0 reference:** `670/670` examples, `0` errors; within noise on most
  primary metrics, but unit-test valid-suite rate is `4.7` points lower, files
  are `1.67-1.72x` larger and token throughput is `20-27%` lower. Not selected.
- **Prompt/token A/B:** full `670`-example run; no canonical prompt was adopted.
- **Qwen2.5-7B generalist baseline:** slower on every task and no routing change.
- **Local CPU profile:** warm TTFT p50 `2.28 s` (1.5B) / `2.29 s` (3B), total
  p50 `7.42 s` / `15.81 s`, peak server-tree RSS `1.14` / `2.06 GiB`, compute
  cost `$0.72` / `$1.54` per 1000 tasks at `$0.35/h`.
- **Quality, errors and security:** AST/Ruff profiles, error-rate proxy,
  security audit v1, 10-prompt adversarial smoke test and regex output filter.
  The filter and static scan are review aids, not a sandbox or a
  vulnerability-detection metric.

Full tables, ablations, confidence intervals and methods are in the
[consolidated final report](01_benchmark/current/final_report.md).

## Routing

### Benchmark routing (quality-optimal)

| Task | Model |
|---|---|
| `code_generation` | Qwen2.5-Coder-3B base |
| `bug_detection` | Qwen2.5-Coder-3B base |
| `code_refactoring` | Qwen2.5-Coder-1.5B SFT v3 |
| `code_explanation` | Qwen2.5-Coder-1.5B SFT v3 |
| `unit_test_generation` | Qwen2.5-Coder-1.5B SFT v3 |
| `code_completion` | Phi-4-mini base |

Optional quality upgrade: Qwen2.5-Coder-3B SFT v3 for
`unit_test_generation` only. Phi-4-mini SFT v3 is documented as a negative
result and is not deployed: its explanation gain is not statistically robust,
and it regresses on code generation, unit tests and completion.

### CPU deployment routing (Q4_K_M)

| Task | Model |
|---|---|
| `code_generation` | Qwen2.5-Coder-3B base |
| `bug_detection` | Qwen2.5-Coder-3B base |
| `code_completion` | Qwen2.5-Coder-3B base |
| `code_refactoring` | Qwen2.5-Coder-1.5B SFT v3 |
| `code_explanation` | Qwen2.5-Coder-1.5B SFT v3 |
| `unit_test_generation` | Qwen2.5-Coder-1.5B SFT v3 |

The quantization evaluation, CPU demo and reference integration client use this
two-model deployment profile.

## Key documents

- [Current results index](01_benchmark/current/README.md)
- [Consolidated final report](01_benchmark/current/final_report.md)
- [Execution-based metrics and final routing](01_benchmark/current/execution_eval_results.md)
- [Seven-model comparison](01_benchmark/current/comparison_sft_v3_all_models.md)
- [SFT v3 data card](01_benchmark/current/sft_v3_data_card.md)
- [Quantization report (Q4_K_M and Q8_0)](01_benchmark/current/quantization/quantized_report.md)
- [Ollama quantization package](01_benchmark/current/quantization/README.md)
- [Security audit and threat model](01_benchmark/current/security/security_report.md)
- [Code-quality profiles (AST + Ruff)](01_benchmark/current/quality/README.md)
- [Error-rate proxy](01_benchmark/current/errors/README.md)
- [Local CPU TTFT/throughput profile](01_benchmark/current/performance/README.md)
- [Full 670-example prompt A/B](01_benchmark/current/optimization/prompt_ab_full.md)
- [Qwen2.5-7B generalist baseline](01_benchmark/current/baseline_generalist/generalist_baseline.md)
- [Guarded 5-minute CPU demo](01_benchmark/current/demo/README.md)

## Repository layout

```text
slm-engineering/01_benchmark/
  current/            Current SFT v3 reports, metrics, notebooks, quantization and demo
  harness/            Prompts, data preparation, sandbox and aggregation
  results/            Small baseline result artefacts
  kaggle_runs/        Baseline Kaggle notebooks
```

Historical v1/v2 documents and notebooks are **not published here**. They are
kept in a local archive outside the Git repository, and older commits remain in
Git history. Do not use them for the final routing.

## Reproduce the evaluation

All GPU work ran on Kaggle T4. Local work is limited to data preparation,
aggregation, sandbox replay and reporting.

```powershell
# Local replay of saved outputs (CPU only)
python slm-engineering/01_benchmark/harness/scripts/compare_runs.py --help

# Sandbox execution backend
python slm-engineering/01_benchmark/harness/scripts/sandbox_runner.py --help
```

The canonical prompts are in
`slm-engineering/01_benchmark/harness/prompts/prompt_registry.py`. The current
notebooks are under `slm-engineering/01_benchmark/current/notebooks/`. Full Q4_K_M and
Q8_0 reproduction and verification commands are in the
[quantization README](01_benchmark/current/quantization/README.md).

## Data and safety

This public repository must never contain:

- benchmark datasets, private tests or hidden references;
- model weights, adapters, checkpoints or training ZIPs;
- notebook outputs or large result archives;
- secrets, tokens or credentials.
