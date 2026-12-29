# Current SLM benchmark — SFT v3

**Summary:** SFT v3 training, six-task evaluation, Q4_K_M deployment, Q8_0
reference evaluation, security audit v1, prompt/token audit, a pilot and a full
670-example prompt A/B, targeted pass@k, a Qwen2.5-7B generalist baseline, a
guarded 5-minute Ollama demo with mock-server API contract tests, a local
TTFT/throughput/memory profile, a repeated p50/p95/RSS and compute-cost
campaign, a static code-quality profile, a Ruff/reference comparison of the Q4
outputs, an error-rate proxy and the reference integration client are complete.
Q4_K_M is the CPU deployment quantization; Q8_0 is a size/quality reference and
is not selected. No canonical prompt was adopted from the pilot or the full
A/B. This directory is the canonical source of truth for the SLM results and the
routing recommendation. Open CDC gaps and the internal handoff are listed at the
end of this file.

Do not use the v1/v2 documents or notebooks for the final routing. They are kept
in a local archive outside this Git repository for traceability only.

## Reports

| Document | Purpose |
|---|---|
| [`final_report.md`](final_report.md) | Consolidated report, results, limitations and CDC gaps |
| [`quantization/unit_test_coverage_report.md`](quantization/unit_test_coverage_report.md) | Unit-test line and branch coverage, FP16 vs Q4_K_M |
| [`security/security_report.md`](security/security_report.md) | Extended static output scan, adversarial prompt smoke test and audit summary |
| [`security/threat_model.md`](security/threat_model.md) | Threat model, deployment controls and integration security checklist |
| [`optimization/prompt_audit.md`](optimization/prompt_audit.md) | Prompt/token audit and safe local-run settings |
| [`optimization/prompt_ab.md`](optimization/prompt_ab.md) | Pilot A/B of current vs concise prompts |
| [`optimization/prompt_ab_full.md`](optimization/prompt_ab_full.md) | Full 670-example Q4_K_M A/B, paired CIs and decisions |
| [`baseline_generalist/generalist_baseline.md`](baseline_generalist/generalist_baseline.md) | Qwen2.5-7B-Instruct Q4_K_M generalist baseline |
| [`passk/README.md`](passk/README.md) | Targeted pass@k method, results and limitations |
| [`passk/passk_summary.md`](passk/passk_summary.md) | Targeted pass@k aggregate results |
| [`quality/README.md`](quality/README.md) | Static AST and Ruff/reference code-quality profiles of Q4 outputs |
| [`errors/README.md`](errors/README.md) | Error-rate proxy (format vs task failure) from the Q4 outputs |
| [`performance/README.md`](performance/README.md) | Local CPU TTFT, throughput, memory and repeated p50/p95/RSS/cost campaign |
| [`demo/README.md`](demo/README.md) | Guarded 5-minute CPU demo, observed timings and integration contract |
| [`demo/INTEGRATION.md`](demo/INTEGRATION.md) | Reference client for the team app (routing, filter, A3b checklist) |
| [`execution_eval_results.md`](execution_eval_results.md) | Authoritative execution-based metrics and final routing |
| [`comparison_sft_v3_all_models.md`](comparison_sft_v3_all_models.md) | Seven-model comparison on the same prompts and tests |
| [`phi4_sft_v3_findings.md`](phi4_sft_v3_findings.md) | Phi-4-mini SFT v3 setup, cost, results and negative conclusion |
| [`qwen_v3_findings.md`](qwen_v3_findings.md) | Qwen2.5-Coder-1.5B SFT v3 setup and results |
| [`qwen3_sft_v3_findings.md`](qwen3_sft_v3_findings.md) | Qwen2.5-Coder-3B SFT v3 setup and optional unit-test use |
| [`qwen3_base_findings.md`](qwen3_base_findings.md) | Qwen2.5-Coder-3B base reference results |
| [`sft_v3_data_card.md`](sft_v3_data_card.md) | SFT v3 dataset construction, counts and limitations |

Machine-readable metrics are in [`metrics/`](metrics/); prompt audit and A/B
aggregates are in [`optimization/`](optimization/); the generalist baseline
aggregate is in [`baseline_generalist/`](baseline_generalist/); targeted pass@k
aggregates are in [`passk/`](passk/); the static quality profile is in
[`quality/`](quality/); the error-rate proxy is in [`errors/`](errors/); the
local latency profile is in [`performance/`](performance/).

## Targeted pass@k

On Kaggle T4, with `n=5`, `k=5`, `temperature=0.2`, the Qwen 3B base Q4_K_M
reaches sampled pass@1 `0.7322` and pass@5 `0.7893` on `code_generation`
(191/242 examples solved at least once). Qwen 1.5B SFT v3 Q4_K_M reaches
`0.9833` pass@1 and pass@5 on `code_refactoring` (59/60); the single miss is a
`re.compile` false positive of the static `compile` guard. This is not global
pass@k; see [`passk/passk_summary.md`](passk/passk_summary.md).

## Full A/B and generalist baseline

The full `670`-example Q4_K_M A/B completed with `0` errors. `unit_test_generation`
is the strongest concise-prompt candidate (`36.8%` fewer prompt tokens,
valid-and-kill-all `0.5059 -> 0.5529`, CI includes zero); `bug_detection` is
cost-only and near chance; `code_generation` saves less than the 10% threshold;
`code_completion` has a small exact-match/edit-similarity drop; and
`code_explanation` loses ROUGE-L significantly. No canonical prompt was adopted.
See [`optimization/prompt_ab_full.md`](optimization/prompt_ab_full.md).

The `Qwen2.5-7B-Instruct` Q4_K_M generalist baseline completed `670/670`. It is
slower on every task (up to `8.7×` on unit-test generation) and does not win
overall: the routed SLM wins generation, completion, unit tests and explanation
ROUGE-L; the generalist wins bug detection on a near-chance task. Its
refactoring `0.0` is dominated by output-format non-compliance (`60/60`
`### Changes` inside the fence; `8/60` parsed after cleaning). No routing
change. See
[`baseline_generalist/generalist_baseline.md`](baseline_generalist/generalist_baseline.md).

## Benchmark routing

This is the quality-optimal benchmark default. The CPU deployment profile is a
separate two-model Q4_K_M profile; see [Deployment quantization](#deployment-quantization).

| Task | Model |
|---|---|
| `code_generation` | Qwen2.5-Coder-3B base |
| `bug_detection` | Qwen2.5-Coder-3B base |
| `code_refactoring` | Qwen2.5-Coder-1.5B SFT v3 |
| `code_explanation` | Qwen2.5-Coder-1.5B SFT v3 |
| `unit_test_generation` | Qwen2.5-Coder-1.5B SFT v3 |
| `code_completion` | Phi-4-mini base |

Optional quality upgrade: Qwen2.5-Coder-3B SFT v3 for
`unit_test_generation` only, if the backend can afford the larger model.

Phi-4-mini SFT v3 is **not adopted**. Its explanation score is numerically the
best, but the paired 95% confidence interval against Qwen 1.5B SFT v3 includes
zero. It also regresses on code generation, unit tests and completion.

## Current Kaggle notebooks

The cleaned notebook sources and `kernel-metadata.json` files are in
[`notebooks/`](notebooks/):

- `qwen15_sft_v3/` and `qwen15_sft_v3_eval/`
- `qwen3_sft_v3/` and `qwen3_sft_v3_eval/`
- `phi4_sft_v3/` and `phi4_sft_v3_eval/`

The baseline Kaggle notebooks remain under
`../kaggle_runs/20261124/` and `../harness/notebooks/`.

## Deployment quantization

The Ollama deployment package is in [`quantization/`](quantization/). It targets
a CPU-only laptop with the two-model profile:

- Qwen2.5-Coder-3B base Q4_K_M for code generation, bug detection and completion;
- Qwen2.5-Coder-1.5B SFT v3 Q4_K_M for refactoring, explanation and unit tests.

This is the laptop profile, not the quality-optimal benchmark default. The
benchmark default in `final_report.md` still uses Phi-4 base for completion and
the 3B SFT adapter for unit tests.

The custom 1.5B SFT v3 GGUF is built on Kaggle from `checkpoint-968`; the laptop
3B base uses the official Ollama tag. The Q4 evaluation used the official HF
Q4_K_M GGUF, which is not claimed to be byte-identical to the Ollama tag. GGUF
files are not committed to Git.

The full 670-example Q4_K_M evaluation is complete on Kaggle T4 and is within
noise of FP16 on all six tasks: see
[`quantization/quantized_report.md`](quantization/quantized_report.md). The
only negative primary deltas are `code_generation` `-0.0083` and
`code_completion` `-0.0241` (two examples each); `bug_detection`, explanation
and unit tests are equal or slightly better. Q8_0 was evaluated on the same
routing split: it is within noise on most primary metrics, but unit-test valid
suites are `4.7` points lower and Q8_0 is `1.67-1.72x` larger with `20-27%`
lower token throughput. Q4_K_M remains deployment.

The standalone CPU demo is in [`demo/`](demo/). Its default three-task path
(unit tests, refactoring, code generation) took about 70 s of model time and
left at least 7.69 GiB of available physical RAM. It is a liveness/usability
demo, not a new benchmark; the refactoring segment exposes the conservative
no-op behaviour of the 1.5B SFT model. `37` standard-library tests (`7` contract
+ `6` integration + `24` filter) with a mock Ollama server cover the request
payload, routing, response parsing, timeout/error propagation, the reference
integration client and the output filter in [`demo/tests/`](demo/tests/). The
filter blocks and redacts high-risk generated APIs; it is a review aid, not a
sandbox. The reference client is `demo/integration_client.py`; the team-app
integrated demo remains an open CDC item.

The local latency profile is in [`performance/`](performance/). On the CPU-only
laptop, the single-run warm TTFT was 2.59 s for the 1.5B and 2.96 s for the 3B;
steady-state throughput was about 9.6–9.9 tok/s and 5.4–5.5 tok/s respectively.
A repeated campaign (3 runs per model/prompt, 64 tokens) gives warm TTFT p50
2.28 s / 2.29 s, total p50 7.42 s / 15.81 s, peak server-tree RSS 1.14 / 2.06
GiB, and a compute cost of `$0.72` / `$1.54` per 1000 tasks at `$0.35/h`. With
`n=3`, p95 is effectively the maximum, not a stable percentile; batching and a
controlled KV-cache test are not measured.

The code-quality profiles are in [`quality/`](quality/). On the final Q4
outputs, syntax validity is 241/242 for code generation, 60/60 for refactoring
and 84/85 for unit tests. Code-generation outputs average 12.3 non-blank lines
and complexity 3.29; refactoring outputs average 4.18 lines, consistent with the
identity/no-op behaviour. Generated tests average about three asserts and no
`pytest.raises`. These are descriptive AST metrics, not correctness scores.

A Ruff `0.17.6` reference comparison adds style/static findings: 387 pairs,
526 generated vs 942 reference findings, mean paired delta `-1.081`. The
refactoring pairs are 60/60 identical, consistent with the identity/no-op
outputs. Generated unit tests have fewer findings mainly because they are much
shorter than the hidden reference modules. This is not a correctness or quality
ranking; see [`quality/lint_q4_outputs.md`](quality/lint_q4_outputs.md).

The Q4 branch-coverage pass found branch arcs in only `7/48` valid unit-test
suites: `26/32` branches covered (`81.25%`), with four suites fully covered.
This small-denominator diagnostic is in
[`quantization/unit_test_coverage_report.md`](quantization/unit_test_coverage_report.md).
Branch coverage outside unit-test generation is not measured.

## Evaluation caveats

The benchmark has 670 examples. One example can move a task score by roughly
0.4–1.7 points depending on the task. Public-benchmark pretraining
contamination is possible; the leakage audit is exact-match only. SFT labels
are templated, the explanation metric is a ROUGE-L proxy, and there is one
training seed and no human evaluation. Use these results for large gaps and
default routing, not for definitive small-gap rankings.

## What is not in Git

Model weights, adapters, checkpoints, training ZIPs, benchmark datasets,
private tests and hidden references are deliberately excluded. They stay on
Kaggle, Hugging Face or private local storage.

## Limitations and open CDC gaps

The open items are batching/concurrent serving, a controlled KV-cache test, the
full-vs-reduced context ablation, energy and full-cost measurements, branch
coverage outside unit-test generation and the team-app integrated demo. The
[consolidated final report](final_report.md) gives the complete public status;
the detailed CDC scope and gap register is kept in the private handoff package.

## Internal handoff

The private transfer, access state and remaining handoff checks are tracked in
[`HANDOFF.md`](../../../HANDOFF.md) and
[`HANDOFF_TRANSFER.md`](../../../HANDOFF_TRANSFER.md). These are working
documents, not the primary evaluation result.
