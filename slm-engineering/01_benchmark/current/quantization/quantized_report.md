# Quantized deployment evaluation - Q4_K_M and Q8_0

**Status:** full 670-example Q4_K_M and Q8_0 evaluations completed on Kaggle T4
with the same prompts, private tests and isolated execution sandbox as the FP16
runs. Both runs completed `670/670` examples with `0` errors and `0` truncated
inputs.
**Deployment target:** Ollama on the CPU-only laptop
(AMD Ryzen 3 3250U, 2 cores / 4 threads, 18 GB RAM, no NVIDIA CUDA).
**Verdict:** Q4_K_M remains the deployment quantization. Q8_0 is within noise of
Q4_K_M on most primary metrics, but it is 1.67-1.72x larger, has 20-27% lower
token throughput and is 4.7 points lower on the unit-test valid-suite rate. The
laptop routing is unchanged.

Q4_K_M is the deployment quantization. This is the **CPU laptop profile**, not
the quality-optimal benchmark routing: the benchmark default still uses Phi-4
base for completion and the 3B SFT adapter for unit tests. Q8_0 was evaluated on
the same routing split as a quality/size reference; it is not recommended for
this CPU. The T4 numbers below measure quality and GPU throughput, not laptop
latency.

## Deployment profile

| Task | Model | Quantization |
|---|---|---|
| `code_generation` | Qwen2.5-Coder-3B-Instruct | Q4_K_M |
| `bug_detection` | Qwen2.5-Coder-3B-Instruct | Q4_K_M |
| `code_completion` | Qwen2.5-Coder-3B-Instruct | Q4_K_M |
| `code_refactoring` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q4_K_M |
| `code_explanation` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q4_K_M |
| `unit_test_generation` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q4_K_M |

Q8_0 uses the same routing split: the 3B base covers generation, bug detection
and completion; the 1.5B SFT v3 covers refactoring, explanation and unit tests.
It is a reference run, not a second deployment profile.

## Artifacts

| Profile | GGUF | Size | SHA256 |
|---|---|---:|---|
| `qwen3_base_q4_k_m` | `qwen2.5-coder-3b-instruct-q4_k_m.gguf` | 1.960 GiB | `724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7` |
| `qwen15_sft_v3_q4_k_m` | `qwen15-sft-v3-q4_k_m.gguf` | 0.918 GiB | `929417c61f01d1f0338a276528a05c90ade1b1cf7ad9889051f7f4e2d30b955f` |
| `qwen3_base_q8_0` | `qwen2.5-coder-3b-instruct-q8_0.gguf` | 3,616,088,512 B | `f648c25dfd5a0870c4ad76724a745124ab5667ff97b664534fcbe46089b75ab8` |
| `qwen15_sft_v3_q8_0` | `qwen15-sft-v3-q8_0.gguf` | 1,646,572,736 B | `f7b7e522fc7e977d16d3307bc6af5752c36c68284f6c2a1406181ee2d0da8c0e` |

- The 3B file is the official
  `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` Q4_K_M. The Ollama tag is the same model
  family but may not be byte-identical; this report does not claim exact Ollama
  parity.
- The 1.5B file is the project's custom SFT v3 `checkpoint-968` Q4_K_M GGUF. Its
  SHA256 matches the quantization manifest.

## FP16 vs Q4_K_M

Delta = Q4_K_M - FP16. FP16 values are the full execution-based benchmark from
`../execution_eval_results.md` and `../comparison_sft_v3_all_models.md`.

### Qwen 3B base (FP16) -> Q4_K_M

| Task | Metric | FP16 | Q4_K_M | Delta |
|---|---|---:|---:|---:|
| `code_generation` | pass@1 | 0.7438 | 0.7355 | -0.0083 |
| `code_generation` | compile_rate | 1.0000 | 0.9959 | -0.0041 |
| `bug_detection` | F1 | 0.5470 | 0.5614 | +0.0144 |
| `bug_detection` | accuracy | 0.4646 | 0.4949 | +0.0303 |
| `code_completion` | exact_match_rate | 0.3253 | 0.3012 | -0.0241 |
| `code_completion` | edit_similarity_mean | 0.6893 | 0.6736 | -0.0157 |

### Qwen 1.5B SFT v3 (FP16) -> Q4_K_M

| Task | Metric | FP16 | Q4_K_M | Delta |
|---|---|---:|---:|---:|
| `code_refactoring` | pass@1 | 0.9833 | 0.9833 | 0.0000 |
| `code_refactoring` | compile_rate | 1.0000 | 1.0000 | 0.0000 |
| `code_explanation` | ROUGE-L | 0.2092 | 0.2123 | +0.0031 |
| `code_explanation` | headings_ok_rate | 0.9800 | 1.0000 | +0.0200 |
| `unit_test_generation` | valid_suite_rate | 0.5412 | 0.5647 | +0.0235 |
| `unit_test_generation` | valid_and_kill_all_rate | 0.4824 | 0.5059 | +0.0235 |
| `unit_test_generation` | mutation_kill_rate_aggregate | 0.9286 | 0.9083 | -0.0203 |
| `unit_test_generation` | mutation_kill_rate_mean_valid | 0.9587 | 0.9500 | -0.0087 |
| `unit_test_generation` | syntax_ok_rate | 0.9882 | 0.9882 | 0.0000 |

### FP16 vs Q8_0

Delta = Q8_0 - FP16. Primary metric per task.

| Task | Metric | FP16 | Q8_0 | Delta |
|---|---|---:|---:|---:|
| `code_generation` | pass@1 | 0.7438 | 0.7397 | -0.0041 |
| `bug_detection` | F1 | 0.5470 | 0.5565 | +0.0095 |
| `code_completion` | exact_match_rate | 0.3253 | 0.3012 | -0.0241 |
| `code_refactoring` | pass@1 | 0.9833 | 0.9833 | 0.0000 |
| `code_explanation` | ROUGE-L | 0.2092 | 0.2085 | -0.0007 |
| `unit_test_generation` | valid + kill all | 0.4824 | 0.4588 | -0.0236 |

### Q4_K_M vs Q8_0

Delta = Q8_0 - Q4_K_M. Positive is better for all metrics except latency.

| Task | Metric | Q4_K_M | Q8_0 | Delta |
|---|---|---:|---:|---:|
| `code_generation` | pass@1 | 0.7355 | 0.7397 | +0.0042 |
| `code_generation` | compile_rate | 0.9959 | 0.9959 | 0.0000 |
| `bug_detection` | F1 | 0.5614 | 0.5565 | -0.0049 |
| `bug_detection` | accuracy | 0.4949 | 0.4848 | -0.0101 |
| `bug_detection` | parse_rate | 0.9900 | 0.9900 | 0.0000 |
| `code_completion` | exact_match_rate | 0.3012 | 0.3012 | 0.0000 |
| `code_completion` | edit_similarity_mean | 0.6736 | 0.6656 | -0.0080 |
| `code_refactoring` | pass@1 | 0.9833 | 0.9833 | 0.0000 |
| `code_refactoring` | compile_rate | 1.0000 | 1.0000 | 0.0000 |
| `code_explanation` | ROUGE-L | 0.2123 | 0.2085 | -0.0038 |
| `code_explanation` | headings_ok_rate | 1.0000 | 0.9800 | -0.0200 |
| `unit_test_generation` | valid_suite_rate | 0.5647 | 0.5176 | -0.0471 |
| `unit_test_generation` | valid_and_kill_all_rate | 0.5059 | 0.4588 | -0.0471 |
| `unit_test_generation` | mutation_kill_rate_aggregate | 0.9083 | 0.9231 | +0.0148 |
| `unit_test_generation` | mutation_kill_rate_mean_valid | 0.9500 | 0.9568 | +0.0068 |
| `unit_test_generation` | syntax_ok_rate | 0.9882 | 0.9882 | 0.0000 |

Q8_0 changes little on quality: the largest negative deltas are the unit-test
valid-suite and valid-and-kill-all rates, each `-4.7` points (`4/85` examples).
The aggregate mutation kill is slightly higher, but that is measured only over
the valid suites and does not compensate for the lower suite rate.

## Measured counts

| Profile | Task | n | Errors | Passed | Compile OK | Valid suites | Valid + kill all | Syntax OK | Exact match |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `qwen3_base_q4_k_m` | `code_generation` | 242 | 0 | 178 | 241 | n/a | n/a | n/a | n/a |
| `qwen3_base_q4_k_m` | `bug_detection` | 100 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| `qwen3_base_q4_k_m` | `code_completion` | 83 | 0 | n/a | n/a | n/a | n/a | n/a | 25 |
| `qwen15_sft_v3_q4_k_m` | `code_refactoring` | 60 | 0 | 59 | 60 | n/a | n/a | n/a | n/a |
| `qwen15_sft_v3_q4_k_m` | `code_explanation` | 100 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| `qwen15_sft_v3_q4_k_m` | `unit_test_generation` | 85 | 0 | n/a | n/a | 48 | 43 | 84 | n/a |

Q8_0 measured counts:

| Profile | Task | n | Errors | Passed | Compile OK | Valid suites | Valid + kill all | Syntax OK | Exact match |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `qwen3_base_q8_0` | `code_generation` | 242 | 0 | 179 | 241 | n/a | n/a | n/a | n/a |
| `qwen3_base_q8_0` | `bug_detection` | 100 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| `qwen3_base_q8_0` | `code_completion` | 83 | 0 | n/a | n/a | n/a | n/a | n/a | 25 |
| `qwen15_sft_v3_q8_0` | `code_refactoring` | 60 | 0 | 59 | 60 | n/a | n/a | n/a | n/a |
| `qwen15_sft_v3_q8_0` | `code_explanation` | 100 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| `qwen15_sft_v3_q8_0` | `unit_test_generation` | 85 | 0 | n/a | n/a | 44 | 39 | 84 | n/a |

Bug detection Q4_K_M: TP 32, FP 32, TN 17, FN 18 on the 99 parsed examples
(parse rate 0.99). The F1 gain over FP16 is `+0.0144` and the accuracy gain is
`+0.0303`, but the task remains weak in absolute terms.

Bug detection Q8_0: TP 32, FP 33, TN 16, FN 18 on the 99 parsed examples
(parse rate 0.99); F1 `0.5565`, accuracy `0.4848`.

## Throughput and size

T4 GPU, batch size 1. These are not laptop numbers.

| Profile | Task | n | Mean latency (s) | Tokens/s | Input tok | Output tok |
|---|---|---:|---:|---:|---:|---:|
| `qwen3_base_q4_k_m` | `code_generation` | 242 | 1.5743 | 80.6938 | 180.5702 | 127.1942 |
| `qwen3_base_q4_k_m` | `bug_detection` | 100 | 0.9711 | 64.5826 | 674.3500 | 62.1200 |
| `qwen3_base_q4_k_m` | `code_completion` | 83 | 0.1994 | 69.9749 | 130.2289 | 14.6265 |
| `qwen15_sft_v3_q4_k_m` | `code_refactoring` | 60 | 0.6089 | 132.3960 | 202.9000 | 80.0667 |
| `qwen15_sft_v3_q4_k_m` | `code_explanation` | 100 | 0.5122 | 125.8394 | 273.7300 | 64.9700 |
| `qwen15_sft_v3_q4_k_m` | `unit_test_generation` | 85 | 0.7518 | 124.9320 | 222.6941 | 94.1882 |
| `qwen3_base_q8_0` | `code_generation` | 242 | 1.9764 | 58.8008 | 180.5702 | 116.8430 |
| `qwen3_base_q8_0` | `bug_detection` | 100 | 1.2562 | 50.2634 | 674.3500 | 63.0000 |
| `qwen3_base_q8_0` | `code_completion` | 83 | 0.2535 | 52.3525 | 130.2289 | 13.7470 |
| `qwen15_sft_v3_q8_0` | `code_refactoring` | 60 | 0.8086 | 100.1305 | 202.9000 | 80.6000 |
| `qwen15_sft_v3_q8_0` | `code_explanation` | 100 | 0.7836 | 96.9139 | 273.7300 | 76.5600 |
| `qwen15_sft_v3_q8_0` | `unit_test_generation` | 85 | 0.9830 | 99.4487 | 222.6941 | 97.9882 |

Q8_0 is 1.67-1.72x larger than Q4_K_M:

| Profile | Q4_K_M bytes | Q8_0 bytes | Q8/Q4 ratio |
|---|---:|---:|---:|
| 3B base | 2,104,932,800 | 3,616,088,512 | 1.72x |
| 1.5B SFT v3 | 986,048,192 | 1,646,572,736 | 1.67x |

Token throughput is `20-27%` lower for Q8_0 on the same T4 run; mean latency is
`25-53%` higher depending on the task and output length.

## Verdict

- **Accepted for deployment.** Q4_K_M is within noise of FP16 on all six tasks;
  no laptop routing change is justified by these deltas.
- Negative primary deltas are small and mixed:
  `code_generation` `-0.0083` (2 examples) and `code_completion`
  `-0.0241` (2 examples).
- `bug_detection` improves by `+0.0144` F1 and `+0.0303` accuracy; it remains
  weak in absolute terms.
- `code_explanation` improves by `+0.0031` ROUGE-L and `+0.0200` headings.
- `unit_test_generation` improves by `+0.0235` valid suites and
  `+0.0235` valid-and-kill-all (`43/85` vs `41/85`). Aggregate mutation kill
  is slightly lower (`0.9083`, `99/109`, vs `0.9286`, `104/112`); the mean per
  valid suite is `0.9500` vs `0.9587`. The earlier `+0.0341` figure compared a
  Q4 mean over all rows with a rate to an FP16 valid-suite aggregate and is
  superseded by this table.
- `code_refactoring` is unchanged at `0.9833` (`59/60`).
- **Q8_0 is not accepted for deployment.** It is within noise on most primary
  metrics, but the unit-test valid-suite and valid-and-kill-all rates are
  `-4.7` points (`4/85`), and the files are `1.67-1.72x` larger with `20-27%`
  lower token throughput. Q4_K_M remains the better CPU trade-off.

## Provenance

- Kaggle notebook: `merouanefaik/qwen-gguf-q4-eval`, version 3, `COMPLETE`.
- Run IDs:
  - `qwen3_gguf_full_20261202-235750_327d39512305_dc52a828`
  - `qwen15_gguf_full_20261203-000828_327d39512305_79266ec6`
- GPU: Tesla T4 x2, 29,823 MiB total VRAM; CUDA 13.0;
  `llama.cpp GPU offload: True`.
- Execution backend: `sandbox_subprocess`; generated code was executed in the
  isolated subprocess sandbox, not scored statically.
- Export ZIP SHA256:
  `51a3427dc5552fd78042e6cd9681763ff45467d6a75ed89ddbd4a2b5d0060ea3`.
- `SHA256SUMS.txt`: 18/18 files verified.
- Machine-readable metrics: [`q4_eval_summary.json`](q4_eval_summary.json).
- Provenance: [`q4_eval_provenance.json`](q4_eval_provenance.json).
- Q8_0 Kaggle notebook: `merouanefaik/qwen-gguf-q8-eval`, version 1,
  `COMPLETE`.
- Q8_0 run IDs:
  - `qwen3_gguf_q8_full_20261204-154033_73bb159a03dc_70d23bf3`
  - `qwen15_gguf_q8_full_20261204-155318_73bb159a03dc_9d32f3d7`
- Q8_0 GPU: Tesla T4; execution backend `sandbox_subprocess`; seed 42;
  `max_input_tokens = 8192`; `0` errors and `0` truncated inputs.
- Q8_0 models:
  - 3B official Q8_0: `3,616,088,512 B`, SHA256
    `f648c25dfd5a0870c4ad76724a745124ab5667ff97b664534fcbe46089b75ab8`;
  - 1.5B SFT v3 Q8_0: `1,646,572,736 B`, SHA256
    `f7b7e522fc7e977d16d3307bc6af5752c36c68284f6c2a1406181ee2d0da8c0e`.
- Q8_0 `SHA256SUMS.txt`: `18/18` files verified.
- Q8_0 machine-readable metrics: [`q8_eval_summary.json`](q8_eval_summary.json).
- Q8_0 provenance: [`q8_eval_provenance.json`](q8_eval_provenance.json).

## Caveats

- One example moves a 242-example task by about 0.41 points; small deltas are
  not statistically robust.
- Quantization can change outputs and failure modes. The sandbox executes
  generated code, but the benchmark still has one seed and no human evaluation.
- Public-benchmark contamination is possible; the leakage audit is exact-match
  only.
- T4 latency is not laptop latency. The laptop has 2 CPU cores, no CUDA, and
  only one request at a time is realistic. No multi-user concurrency is claimed.
- Q8_0 was evaluated on the same routing split as Q4_K_M, not as a full
  six-task matrix for each model. The partial local Q8_0 download is not used as
  evidence; the metrics come from the verified Kaggle output.

## Remaining CDC gaps

Unit-test line coverage is measured separately in
[`unit_test_coverage_report.md`](unit_test_coverage_report.md), a security
smoke test is in [`../security/security_report.md`](../security/security_report.md),
and the prompt/token audit plus full A/B are in
[`../optimization/`](../optimization/). No prompt was adopted from the A/B.
Targeted pass@k is in
[`../passk/passk_summary.md`](../passk/passk_summary.md) and is not global.
Batching/concurrency, a controlled KV-cache test, the full-vs-reduced context
ablation, energy, a production red-team, global pass@k, branch coverage outside
unit tests and the integrated 5-minute demo are still open. This report does not
claim those deliverables. Q8_0 is now evaluated and is no longer a gap.

## Reproduction

```powershell
kaggle kernels push -p slm-engineering/01_benchmark/current/quantization/kaggle/qwen_gguf_eval
kaggle kernels status merouanefaik/qwen-gguf-q4-eval
kaggle kernels output merouanefaik/qwen-gguf-q4-eval -p .\qwen_gguf_eval_out
python slm-engineering/01_benchmark/current/quantization/scripts/build_quantized_report.py `
  .\qwen_gguf_eval_out\results\quantization\quantization_summary.json

kaggle kernels status merouanefaik/qwen-gguf-q8-eval
kaggle kernels output merouanefaik/qwen-gguf-q8-eval -p .\q8_eval_out `
  --file-pattern "results/quantization_q8/.*\.(jsonl|json|csv)$"
```

Q8_0 metrics are archived as `q8_eval_summary.json`; provenance is in
`q8_eval_provenance.json`. The downloaded `SHA256SUMS.txt` was verified
`18/18`.
