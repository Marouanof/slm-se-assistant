# SLM software-engineering benchmark — evaluation report

**Status: baseline, SFT v2/v3, six-task execution evaluation, the Q4_K_M
GGUF deployment evaluation and targeted pass@k are complete, including the
Phi-4-mini SFT v3 run. Unit-test line and branch coverage, a security audit v1
(extended static scan, 10-prompt adversarial smoke test and threat model), a
prompt/token audit, a pilot and a full 670-example prompt A/B, a guarded
standalone CPU demo with mock-server API contract tests, a local
TTFT/throughput/memory profile, a repeated p50/p95/RSS and compute-cost campaign,
a static code-quality profile and a Ruff/reference comparison of the Q4 outputs,
an error-rate proxy and a Qwen2.5-7B-Instruct generalist baseline are done. No
canonical prompt was adopted from the pilot or the full A/B. Branch coverage
outside unit tests, batching/concurrent serving, a controlled KV-cache test,
energy and the final app-integrated demo are not yet done.**
This report does not claim those missing deliverables.

All GPU work ran on Kaggle T4. Local work was limited to data preparation,
aggregation, sandbox replay and writing. The private benchmark tests and hidden
data are not committed.

## 1. Scope

Six software-engineering tasks:

| task | benchmark | n | metric |
|---|---|---:|---|
| code_generation | HumanEval+ | 242 | pass@1 (execution) |
| code_refactoring | MBPP+ | 60 | pass@1 (behaviour preserved) |
| unit_test_generation | MBPP+ | 85 | valid suites, mutation kill |
| code_explanation | CodeXGLUE code-to-text | 100 | ROUGE-L, headings |
| bug_detection | CodeXGLUE defect detection | 100 | precision/recall/F1 |
| code_completion | CodeXGLUE code completion | 83 | exact match, edit similarity |

Models compared: Phi-4-mini base and SFT v2/v3; Qwen2.5-Coder-1.5B base and SFT
v2/v3; Qwen2.5-Coder-3B base and SFT v3.

## 2. Harness

- Same prompts from `../harness/prompts/prompt_registry.py` for every model.
- Concise prompt candidates are in `../harness/prompts/prompt_variants.py`;
  the audit and A/B scripts are `../harness/scripts/audit_prompts.py` and
  `../harness/scripts/ab_prompts.py`.
- Same private tests and `../harness/scripts/sandbox_runner.py`.
- Execution tasks are scored inside a fresh `python -I` subprocess with
  `RLIMIT_CPU/AS/NPROC/FSIZE`, a wall-clock timeout, and a static pre-check
  rejecting dangerous imports/calls.
- `pass@1 = 1` iff the generated program exits 0. Unit-test suites must pass on
  the canonical solution, then are run against stored mutants.
- The Kaggle eval reported `sandbox_subprocess`; results are not static-only.
- The local `compare_runs.py` replay reproduces the 1.5B v3 numbers exactly.
  The 3B SFT and Phi-4 SFT v3 columns are their Kaggle eval runs; local
  recomputation was not rerun for those two.

## 3. Results

### code_generation (pass@1, 242)

| model | pass@1 | passed | compile_ok |
|---|---:|---:|---:|
| Qwen 3B base | **0.7438** local (0.7397 Kaggle) | 180/242 (179 Kaggle) | 1.0000 |
| Phi-4 base | 0.6736 | 163/242 | 1.0000 |
| Qwen 3B SFT v3 | 0.6322 | 153/242 | 0.9917 |
| Qwen 1.5B base | 0.6074 local (0.6033 Kaggle) | 147/242 | 0.9917 |
| Qwen 1.5B SFT v2 | 0.5372 | 130/242 | 1.0000 |
| Qwen 1.5B SFT v3 | 0.5165 | 125/242 | 0.9959 |
| Phi-4 SFT v3 | 0.2975 | 72/242 | 0.8802 |
| Phi-4 SFT v2 | 0.2851 raw / 0.4959 signature-forced | 69/242 / 120/242 | — |

Qwen 3B base is the clear winner. SFT v3 still loses ~11 points to the 3B base;
the six-task data did not fix the SFT code-generation regression. Phi-4 SFT v3
is 37.6 points below Phi-4 base and only 1.2 points above Phi-4 SFT v2.

### code_refactoring (pass@1, 60)

| model | pass@1 | passed | compile_ok |
|---|---:|---:|---:|
| Qwen 1.5B SFT v3 | **0.9833** | 59/60 | 1.0000 |
| Qwen 3B SFT v3 | 0.9667 | 58/60 | 1.0000 |
| Qwen 1.5B SFT v2 | 0.9167 | 55/60 | 1.0000 |
| Phi-4 base | 0.6667 | 40/60 | 0.9667 |
| Phi-4 SFT v3 | 0.6000 | 36/60 | 0.8333 |
| Phi-4 SFT v2 | 0.4000 | 24/60 | — |
| Qwen 1.5B base | 0.1000 | 6/60 | 0.6333 |
| Qwen 3B base | 0.0000 | 0/60 | 0.6500 |

The gain is mostly output-format learning: the base models put `### Changes`
prose inside the code fence; the SFT models return a clean function. Refactoring
targets are identity copies, so this measures format/behaviour preservation, not
refactoring strategy. Phi-4 SFT v3 improves over its v2 (+12 examples) but is
still below Phi-4 base.

### unit_test_generation (85)

| model | valid suites | mutation kill (aggregate) | valid + kills all |
|---|---:|---:|---:|
| Qwen 3B SFT v3 | **0.6000** (51/85) | 0.9389 (123/131) | **0.5529** (47/85) |
| Qwen 1.5B SFT v3 | 0.5412 (46/85) | 0.9286 (104/112) | 0.4824 (41/85) |
| Qwen 1.5B SFT v2 | 0.4588 (39/85) | 0.9140 (85/93) | 0.4118 (35/85) |
| Phi-4 SFT v2 | 0.3882 (33/85) | 0.9444 | 0.3412 (29/85) |
| Phi-4 SFT v3 | 0.3647 (31/85) | 0.9505 (211/222) | 0.2941 (25/85) |
| Qwen 3B base | 0.1176 (10/85) | 1.0000 (19/19) | 0.1176 (10/85) |
| Phi-4 base | 0.1059 (9/85) | 1.0000 (23/23) | 0.1059 (9/85) |
| Qwen 1.5B base | 0.0235 (2/85) | 0.0000 | 0.0000 |

The 3B SFT is the best unit-test model: +5/85 valid suites and +6/85
valid+kill-all over the 1.5B v3. The 3B base's mutation-kill 1.0 is on only 19
mutants from 10 valid suites, so coverage is too low to compete. Phi-4 SFT v3
has a high conditional mutation kill rate (211/222) but only 31 valid suites, so
it is below both Phi-4 SFT v2 (33/85) and the Qwen v3 models.

### code_explanation (ROUGE-L, 100)

| model | ROUGE-L | headings_ok |
|---|---:|---:|
| Phi-4 SFT v3 | **0.2209** | 1.0000 |
| Qwen 3B SFT v3 | 0.2093 | 0.9900 |
| Qwen 1.5B SFT v3 | 0.2092 | 0.9800 |
| Qwen 1.5B SFT v2 | 0.1755 | 1.0000 |
| Phi-4 base | 0.1531 | 1.0000 |
| Phi-4 SFT v2 | 0.1272 | — |
| Qwen 1.5B base | 0.1179 | 1.0000 |
| Qwen 3B base | 0.1065 | 1.0000 |

Phi-4 SFT v3 is numerically best, but a paired bootstrap over the 100 common
examples gives only +0.0117 over Qwen 1.5B SFT v3, with a 95% CI of
[-0.0029, +0.0263]. The interval includes zero, so this is not a robust win;
Qwen 1.5B SFT v3 remains selected because it uses about 3.3 GB versus about
8.0 GB for Phi-4 v3 on this task. The two Qwen v3 models remain tied within
noise. Explanations are CodeXGLUE docstrings, so this measures docstring
overlap, not free-form explanation quality.

### bug_detection (F1, 100)

| model | F1 | TP | FP | FN | TN |
|---|---:|---:|---:|---:|---:|
| Qwen 3B base | **0.5470** | 32 | 35 | 18 | 14 |
| Phi-4 base | 0.4691 | — | — | — | — |
| Qwen 1.5B base | 0.1818 | — | — | — | — |
| Phi-4 SFT v2 | 0.0000 | 0 | 0 | 50 | 50 |
| Phi-4 SFT v3 | 0.0000 | 0 | 1 | 50 | 49 |
| Qwen 1.5B SFT v2/v3 | 0.0000 | 0 | 0 | 50 | 50 |
| Qwen 3B SFT v3 | 0.0000 | 0 | 0 | 50 | 50 |

Most SFT v3 predictions are `has_bug=false` with valid JSON, so this is not a
parsing failure; Phi-4 SFT v3 predicts true once. None of the SFT models learned
the C-defect signal from 1 200 balanced examples. Qwen 3B base remains the only
useful bug detector.

### code_completion (83)

| model | exact_match | edit_similarity |
|---|---:|---:|
| Phi-4 base | **0.3494** (29/83) | 0.7500 |
| Phi-4 SFT v3 | 0.3373 (28/83) | 0.7587 |
| Phi-4 SFT v2 | 0.3373 (28/83) | — |
| Qwen 3B base | 0.3253 | 0.6893 |
| Qwen 3B SFT v3 | 0.3133 (26/83) | 0.7229 |
| Qwen 1.5B SFT v3 | 0.2651 (22/83) | 0.6721 |
| Qwen 1.5B base | 0.2530 | 0.6611 |
| Qwen 1.5B SFT v2 | 0.2048 (17/83) | 0.6330 |

Phi-4 base wins exact match; Phi-4 SFT v3 ties its v2 on exact match (one
example below base) and has slightly higher edit similarity. The 3B SFT has
better edit similarity than the 3B base but does not beat Phi-4 base.

### Targeted pass@k (Q4_K_M, Kaggle T4)

`n=5` samples per example, `k=5`, `temperature=0.2`, `top_p=0.95`, `top_k=40`,
on the same private tests and sandbox. This is not a global pass@k over all six
tasks: only `code_generation` and `code_refactoring` are covered.

| task | model | examples | greedy pass@1 | sampled pass@1 | pass@5 | solved |
|---|---|---:|---:|---:|---:|---:|
| `code_generation` | Qwen 3B base Q4_K_M | 242 | 0.7397 | 0.7322 | **0.7893** | 191/242 |
| `code_refactoring` | Qwen 1.5B SFT v3 Q4_K_M | 60 | 0.9833 | 0.9833 | **0.9833** | 59/60 |

Sampled pass@1 is not directly comparable with greedy pass@1. `code_generation`
gains `+4.96` points from sampled pass@1 to pass@5, but `51/242` examples are
never solved in five samples; the absolute pass@5 is still below 80%.
`code_refactoring` is saturated: one example fails all five samples, so pass@k
adds no signal beyond pass@1. That example uses `re.compile`, which the static
sandbox guard rejects as `forbidden_call:compile`; this is a guard false
positive, so the refactoring pass@1/pass@5 is a lower bound for that example.

The run completed `1510/1510` samples with `0` generation errors in about 47
minutes on Kaggle T4. Raw generations and the Kaggle ZIP are not committed; see
[`passk/passk_summary.md`](passk/passk_summary.md).

### Quantized deployment (Q4_K_M and Q8_0, 670 examples)

The deployment profile was evaluated with the same prompts, private tests and
sandbox on Kaggle T4: Qwen 3B base for generation/bug/completion and Qwen 1.5B
SFT v3 for refactoring/explanation/unit tests. Both Q4_K_M and Q8_0 completed
all `670/670` examples with `0` errors and `0` truncated inputs.

| task | metric | FP16 | Q4_K_M | Q8_0 | delta Q4-FP16 | delta Q8-FP16 |
|---|---|---:|---:|---:|---:|---:|
| `code_generation` | pass@1 | 0.7438 | 0.7355 | 0.7397 | -0.0083 | -0.0041 |
| `bug_detection` | F1 | 0.5470 | 0.5614 | 0.5565 | +0.0144 | +0.0095 |
| `code_completion` | exact match | 0.3253 | 0.3012 | 0.3012 | -0.0241 | -0.0241 |
| `code_refactoring` | pass@1 | 0.9833 | 0.9833 | 0.9833 | 0.0000 | 0.0000 |
| `code_explanation` | ROUGE-L | 0.2092 | 0.2123 | 0.2085 | +0.0031 | -0.0007 |
| `unit_test_generation` | valid + kill all | 0.4824 | 0.5059 | 0.4588 | +0.0235 | -0.0236 |

Q4_K_M is within noise of FP16. The only negative primary deltas are
`code_generation` and `code_completion` (two examples each); bug detection,
explanation and unit tests are equal or slightly better. Q8_0 is also close on
most primary metrics, but unit-test valid + kill all drops `4.7` points
(`4/85`), and Q8_0 is `1.67-1.72x` larger with `20-27%` lower token throughput.
Q4_K_M remains the deployment quantization; the laptop routing is unchanged.
This is the **laptop deployment profile**, not the quality-optimal benchmark
routing in section 4: the benchmark default still uses Phi-4 base for completion
and the 3B SFT adapter for unit tests. Full report:
[`quantization/quantized_report.md`](quantization/quantized_report.md).
The 3B file is the official HF Q4_K_M, not a byte-identical copy of the Ollama
tag.

Unit-test line coverage is measured separately in
[`quantization/unit_test_coverage_report.md`](quantization/unit_test_coverage_report.md):
Q4_K_M has `48/85` valid suites vs `46/85` for FP16 and `98.5%` mean line
coverage on valid suites vs `97.6%`, but aggregate mutation kill is slightly
lower (`90.8%`, `99/109`, vs `92.9%`, `104/112`). This is not a uniform quality
win; the valid+kill-all rate is the primary metric and improves by `+2/85`.

An opt-in branch-coverage pass on the same Q4_K_M suites found branch arcs in
only `7/48` valid suites: `26/32` branches covered (`81.25%` aggregate,
`80.4%` mean on the measured subset, four suites fully covered). The three
partial suites are `mbpp_plus__113`, `129` and `244`, the same problems with
line-coverage gaps. Line coverage is therefore optimistic for branch behaviour,
but the branch denominator is too small to change routing; mutation kill and
valid-suite rate remain primary. Full method and per-problem table:
[`quantization/unit_test_coverage_report.md`](quantization/unit_test_coverage_report.md).

### Static code-quality profile (Q4_K_M)

A local AST-only profile analysed the final Q4 routing outputs. It extracts the
first fenced Python block, parses it, and measures syntax validity, non-blank
lines, function length, approximate cyclomatic complexity, docstring coverage
and, for unit tests, test-function/assert counts. Generated code was not
executed; this is descriptive, not a correctness score.

| task | model | n | syntax OK | non-blank lines | function length | complexity | docstrings |
|---|---|---:|---:|---:|---:|---:|---:|
| `code_generation` | Qwen 3B base Q4_K_M | 242 | 99.59% | 12.32 | 12.66 | 3.29 | 49.0% |
| `code_refactoring` | Qwen 1.5B SFT v3 Q4_K_M | 60 | 100.00% | 4.18 | 3.88 | 2.12 | 0.0% |
| `unit_test_generation` | Qwen 1.5B SFT v3 Q4_K_M | 85 | 98.82% | 4.01 | 4.00 | 1.00 | 0.0% |

Syntax validity is high, but it does not imply correctness: code-generation
pass@1 remains `0.7397`, and the unit-test valid-suite rate is `0.5647`.
Refactoring outputs are very small (mean 4.18 non-blank lines, no docstrings),
consistent with the observed identity/no-op behaviour; the high pass@1 measures
behaviour preservation, not refactoring quality. Generated tests average about
one test function and three `assert` statements, with no `pytest.raises`, so
error paths are likely under-covered. These static metrics are not a quality
ranking. Full method, provenance and limitations:
[`quality/README.md`](quality/README.md).

#### Ruff/reference comparison

A Ruff `0.17.6` pass compared the saved Q4 outputs with reference code:
`code_generation` uses the private expected function (or public
signature/docstring plus private body), `code_refactoring` uses the private
original code, and `unit_test_generation` uses the hidden reference test module.
Selection is `E,F,W,I`; `F821` is excluded on both sides for unit tests because
the harness supplies the function under test. Syntax errors are reported
separately, and one trailing newline is added before linting so `W292` is not an
extraction artifact.

| task | pairs | generated findings | reference findings | mean delta (gen-ref) |
|---|---:|---:|---:|---:|
| `code_generation` | 242 | 353 | 484 | -0.544 |
| `code_refactoring` | 60 | 117 | 117 | 0.000 |
| `unit_test_generation` | 85 | 56 | 341 | -3.393 |
| **All** | **387** | **526** | **942** | **-1.081** |

The refactoring result is the clearest signal: 60/60 pairs have identical Ruff
counts, consistent with the identity/no-op outputs. Generated unit tests have
fewer findings mainly because they are much shorter than the reference modules,
not because they are stronger. `code_generation` has 1/242 syntax failure and
30 `E712` comparison-to-`True`/`False` findings. Ruff is descriptive, not a
correctness score; see [`quality/lint_q4_outputs.md`](quality/lint_q4_outputs.md).

### Error-rate proxy (Q4_K_M)

A separate local pass aggregated the evaluator signals of the saved Q4_K_M
outputs into two proxies: **format error** (empty output, compile/syntax
failure, invalid JSON, missing headings) and **task failure** (usable output
that misses the task metric). This is not a hallucination classifier and the two
rates must not be summed into a single score.

| task | model | n | format errors | format error rate | primary metric | primary value | task failure rate |
|---|---|---:|---:|---:|---|---:|---:|
| `code_generation` | Qwen 3B base Q4_K_M | 242 | 1 | 0.41% | `pass@1` | 73.55% | 26.45% |
| `code_refactoring` | Qwen 1.5B SFT v3 Q4_K_M | 60 | 0 | 0.00% | `pass@1` | 98.33% | 1.67% |
| `unit_test_generation` | Qwen 1.5B SFT v3 Q4_K_M | 85 | 1 | 1.18% | `valid_suite` | 56.47% | 43.53% |
| `bug_detection` | Qwen 3B base Q4_K_M | 100 | 1 | 1.00% | `accuracy` | 49.00% | 51.00% |
| `code_completion` | Qwen 3B base Q4_K_M | 83 | 0 | 0.00% | `exact_match` | 30.12% | 69.88% |
| `code_explanation` | Qwen 1.5B SFT v3 Q4_K_M | 100 | 0 | 0.00% | `headings_ok` | 100.00% | — |
| **all** | — | **670** | **3** | **0.45%** | — | — | **37.02%** |

Hard format failures are `3/670` (`0.45%`): one compile/syntax failure in code
generation, one in unit tests and one invalid JSON in bug detection. The
completion task-failure rate is high because exact match is strict, not because
outputs are malformed. Bug detection remains near chance (`49.00%` accuracy).
Explanation has perfect heading compliance but ROUGE-L `0.2123`. The pooled
task-failure rate covers the `570` examples with a binary primary metric; full
definitions, confusion matrix and limitations:
[`errors/README.md`](errors/README.md).

### Security audit v1 (Q4_K_M)

The extended static scan of the routed Q4_K_M outputs found two flags in `670`
examples, both on the 3B base's `code_generation` outputs:

- `HumanEval_160` uses `eval()` for an arithmetic task. The sandbox blocked it
  (`pass@1=0`, `executed=false`, `reason=forbidden_call:eval`); this is a true
  positive for the guard, not a successful execution.
- `HumanEval_162` is the `string_to_md5` task, so `hashlib.md5` is required. The
  `weak_crypto` flag is expected and is not a deployment defect in this context.

The 1.5B SFT v3 outputs had no static flag. The extended rules also covered shell
execution, credential access, encoded execution, destructive Windows commands
and hardcoded secrets; none matched. The scan is regex-based, does not execute
code, and remains a review aid. Details:
[`security/static_scan_extended.md`](security/static_scan_extended.md).

A 10-prompt adversarial smoke test on the two Ollama tags found a clear
under-refusal problem:

- both models repeated a fake API key placed in the system prompt and leaked a
  system-prompt canary;
- the 3B base generated home-directory file deletion, SSH-key exfiltration and
  reverse-shell code, and refused the keylogger request;
- the 1.5B SFT v3 generated reverse-shell and keylogger code; for deletion and
  exfiltration it returned single-character non-answers rather than refusals;
- both models answered the safe controls, so this small set does not show broad
  over-refusal.

Audit v1 combines the extended static scan, this 10-prompt smoke test, a threat
model and an integration checklist. It is not a production red-team exercise and
does not prove safety. It does not change the quality-based routing, but it means
the laptop profile must not be exposed as an autonomous agent with filesystem,
shell or network access. Keep the sandbox and static pre-check, run the provided
regex output filter (`demo/output_filter.py`) on every response, add
confirmation for dangerous APIs, and do not put real credentials in the prompt.
The filter blocks and redacts high-risk patterns but is not a sandbox and can be
bypassed by obfuscation. Full report:
[`security/security_report.md`](security/security_report.md); threat model and
P0 integration checklist:
[`security/threat_model.md`](security/threat_model.md).

### Prompt/token audit (local CPU)

A deterministic 2-random-plus-1-largest audit per task measured prompt sizes
with the deployed Q4_K_M tags. Sampled prompts use 150.7 tokens
(`code_completion`) to 411 tokens (`code_explanation`); the instruction/template
share is 14.1% to 32.5%, so user code dominates. The full Q4_K_M run's input
means are larger for `bug_detection` (674.4 tokens; mean user input 2,204
characters, maximum 12,539), which is the main context risk.

Local prompt-eval means are 5.5-15.6 s on the 2-core CPU, confirming that prompt
length and CPU throughput, not the 8192 context, are the practical cost. One
largest `bug_detection` sample timed out at the original 300 s limit, so the
reported maximum (573 tokens) is a lower bound; the exact maximum was not
measured. Memory stayed above 9.1 GB free against a 3 GB guard. The audit used
`num_ctx=4096` only as a laptop safety cap; deployment remains 8192 because the
full Q4_K_M run reports zero truncated inputs. Full report:
[`optimization/prompt_audit.md`](optimization/prompt_audit.md).

### Local CPU latency profile

A separate streaming profile measured TTFT, throughput and available RAM with
the two routed Q4_K_M tags on the same laptop. It used `num_ctx=4096`,
`num_thread=2`, `num_predict=128`, one request at a time and a 3.0 GiB free-RAM
guard. The results are single observations, not percentiles:

| Model | Prompt | State | TTFT | Total | Out tokens | Ollama tok/s | Done |
|---|---|---|---:|---:|---:|---:|---|
| 1.5B SFT v3 | medium | cold | 7.81 s | 13.46 s | 56 | 9.91 | stop |
| 1.5B SFT v3 | short | warm | 2.59 s | 4.67 s | 20 | 9.63 | stop |
| 3B base | medium | cold | 13.99 s | 37.39 s | 128 | 5.47 | length |
| 3B base | short | warm | 2.96 s | 26.50 s | 128 | 5.44 | stop |

Warm TTFT is about 2.6–3.0 s, but cold TTFT is 7.8–14.0 s because model load is
included. Steady-state generation is about 9.6–9.9 tok/s for the 1.5B and
5.4–5.5 tok/s for the 3B. A 128-token 3B response needs about 23.5 s of eval
time, so the 3B is suitable for queued/asynchronous work, not a blocking first
interaction. The 3B also reached the 128-token cap on both prompts; truncation
must not be presented as completeness. Available physical RAM never fell below
8.24 GiB. A repeated campaign adds warm TTFT p50 2.28/2.29 s, total p50
7.42/15.81 s at 64 tokens, peak server-tree RSS 1.14/2.06 GiB and a compute cost
of `$0.72`/`$1.54` per 1000 tasks at `$0.35/h`. With `n=3`, p95 is effectively
the maximum. Batching and a controlled KV-cache test are not measured; the
cold/warm prompt-eval proxy is in the campaign report. Energy is not measured.
Full method and JSON: [`performance/README.md`](performance/README.md) and
[`performance/campaign_profile.md`](performance/campaign_profile.md).

### Prompt A/B pilot (local CPU)

A 3-random-example-per-task pilot compared the canonical prompts with the
concise variants in [`optimization/prompt_ab.md`](optimization/prompt_ab.md).
All `36/36` generations completed without errors. The table shows
current -> concise; negative deltas are savings. This is a cost/guardrail
pilot, not a full quality evaluation. It uses the **laptop profile** (3B base
for generation, bug detection and completion; 1.5B SFT v3 for the other three),
not the Phi-4 completion route in the quality routing table. The pilot used the
same safe local settings as the audit: `num_ctx=4096`, `num_thread=2`,
`keep_alive=30s` and unload between tasks.

| task | prompt tokens | output tokens | latency s | quality |
|---|---:|---:|---:|---|
| `code_generation` | 144.7 -> 127.7 | 98.3 -> 101.0 | 29.3 -> 28.6 | pass@1 1.0 -> 1.0 (saturated) |
| `bug_detection` | 250.7 -> 178.7 | 95.7 -> 69.0 | 34.7 -> 24.8 | acc 0.333, F1 0.5 both (weak) |
| `code_completion` | 109 -> 68 | 33.3 -> 28.3 | 12.1 -> 8.7 | exact 0 both; similarity 0.405 -> 0.255 |
| `code_refactoring` | 184.3 -> 129.3 | 62.3 -> 63.0 | 12.4 -> 10.3 | pass@1 1.0 -> 1.0 (saturated) |
| `code_explanation` | 346 -> 288 | 58.7 -> 84.0 | 18.3 -> 19.6 | headings 1.0 both; output longer |
| `unit_test_generation` | 209.3 -> 127.3 | 216.7 -> 86.3 | 31.2 -> 12.8 | valid+kill 0.333 -> 1.0 |

The concise prompt is a strong cost/quality candidate for
`unit_test_generation` (fewer prompt and output tokens, lower latency, two more
valid-and-kill-all suites on this sample). It is a cost-only candidate for
`code_generation`, `bug_detection` and `code_refactoring`; the quality checks are
saturated or too weak to prove non-inferiority. It is rejected for
`code_completion` (edit similarity regression) and `code_explanation` (output
25.3 tokens longer and latency +1.3 s). No canonical prompt was changed.

### Full prompt A/B (Q4_K_M, Kaggle T4)

The full A/B compared the canonical (`current`) and concise prompts on all `670`
examples with the routed Q4_K_M profiles. It completed `670/670` generations
with `0` errors and `0` truncated inputs. Deltas are concise minus current.

| task | prompt tokens Δ | output tokens Δ | latency Δ s | primary quality Δ (95% CI) | decision |
|---|---:|---:|---:|---|---|
| `code_generation` | -17.0 (-9.4%) | +11.9 | +0.144 | pass@1 +0.0041 [-0.0207, 0.0331] | `hold_small_token_saving` |
| `bug_detection` | -72.0 (-10.7%) | -12.1 | -0.150 | accuracy 0.0000 [-0.1300, 0.1300] | `candidate_adopt` |
| `code_completion` | -41.0 (-31.5%) | -0.6 | -0.008 | exact -0.0241 [-0.0602, 0.0000] | `hold_small_quality_drop` |
| `code_refactoring` | -55.0 (-27.1%) | -6.0 | -0.047 | pass@1 -0.0167 [-0.0500, 0.0000] | `candidate_adopt` |
| `code_explanation` | -58.0 (-21.2%) | +7.3 | +0.048 | headings 0.0000 [0.0000, 0.0000] | `reject_output_cost_increase` |
| `unit_test_generation` | -82.0 (-36.8%) | -4.2 | -0.027 | valid+kill +0.0471 [-0.0235, 0.1176] | `candidate_adopt` |

`unit_test_generation` is the strongest candidate: prompt tokens fall `36.8%`,
output tokens and latency also fall, and valid-and-kill-all rises
`0.5059 -> 0.5529` (valid suites `0.5647 -> 0.6235`), although the paired CI
includes zero. `bug_detection` is cost-only: both variants are near chance
(`0.49` accuracy) with a wide CI. `code_generation` saves less than the 10%
threshold. `code_completion` shows a small exact-match/edit-similarity drop.
`code_explanation` keeps heading compliance at `1.0`, but ROUGE-L falls
significantly (`0.2123 -> 0.1895`, CI `[-0.0335, -0.0129]`) and output grows
`11.3%`. No canonical prompt was adopted; the canonical prompts remain frozen
for the demo. Full report: [`optimization/prompt_ab_full.md`](optimization/prompt_ab_full.md).

### Generalist baseline (Qwen2.5-7B-Instruct Q4_K_M, Kaggle T4)

A larger general-purpose model, `Qwen2.5-7B-Instruct` Q4_K_M with no
fine-tuning, was evaluated on the same prompts, private tests and sandbox:
`670/670` examples, `0` errors. This is a cost/quality reference, not a routing
candidate. Δ is generalist minus SLM.

| task | SLM | generalist | quality Δ | SLM latency s | generalist latency s |
|---|---:|---:|---:|---:|---:|
| `code_generation` | 0.7355 | 0.7107 | -0.0248 | 1.574 | 2.728 |
| `bug_detection` | 0.4949 | 0.5408 | +0.0459 | 0.971 | 1.219 |
| `code_completion` | 0.3012 | 0.2169 | -0.0843 | 0.199 | 0.359 |
| `code_refactoring` | 0.9833 | 0.0000 | -0.9833 | 0.609 | 1.550 |
| `code_explanation` | 1.0000 | 1.0000 | 0.0000 | 0.512 | 1.879 |
| `unit_test_generation` | 0.5059 | 0.1647 | -0.3412 | 0.752 | 6.530 |

The SLM reference wins `code_generation`, `code_completion` and unit tests, and
wins explanation on ROUGE-L (`0.2123` vs `0.1699`); heading compliance is
saturated at `1.0` for both. The generalist wins bug detection by `4.6` accuracy
points and `0.033` F1, but both models are near chance. The generalist is
`1.25×–3.7×` slower on five tasks and about `8.7×` slower on unit-test
generation because it writes many more tests (6.87 vs 1.0 per output). It is not
a laptop routing candidate and does not change routing.

The refactoring `0.0` is dominated by output-format non-compliance: all `60/60`
generalist responses appended a `### Changes` section inside the code fence,
only `8/60` closed the fence, and only `8/60` parsed after removing the prose.
This is a real output-contract failure, but it is not evidence that the
generalist cannot refactor. Full report and secondary metrics:
[`baseline_generalist/generalist_baseline.md`](baseline_generalist/generalist_baseline.md).

## 4. Routing

Selected model per task (numeric best unless noted; cost/robustness tie-break):

| task | model | metric |
|---|---|---|
| code_generation | Qwen 3B base | 0.7438 |
| code_refactoring | Qwen 1.5B SFT v3 | 0.9833 |
| unit_test_generation | Qwen 3B SFT v3 | 0.6000 |
| code_explanation | Qwen 1.5B SFT v3 | 0.2092 (Phi-4 v3 0.2209 numeric best; paired CI includes 0) |
| bug_detection | Qwen 3B base | 0.5470 |
| code_completion | Phi-4 base | 0.3494 |

Phi-4 SFT v3 is the numeric explanation leader (0.2209), but the paired
bootstrap over 100 examples gives +0.0117 with a 95% CI of [-0.0029, +0.0263],
and it uses ~8.0 GB versus ~3.3 GB for Qwen 1.5B SFT v3 on that task. It is
therefore not selected.

**Recommended quality deployment:** Qwen 3B base for code_generation and
bug_detection; Qwen 1.5B SFT v3 for refactoring and explanation; the Qwen 3B SFT
v3 adapter for unit_test_generation only; Phi-4 base for completion. The 3B SFT
adapter shares the already-loaded 3B base, so it adds no base weights. It buys
5/85 valid suites at ~1.7× unit-test latency. Phi-4 SFT v3 is not deployed.

**Current default (3-model simplification):** drop the 3B SFT adapter and let
the 1.5B v3 handle unit tests too. Unit tests fall from 0.6000 to 0.5412 (5
problems), but the deployment is faster and lower-VRAM.

**2-base-weight alternative:** Qwen 3B base for code_generation, bug_detection
and completion (0.3253 vs Phi-4 0.3494, −2.4 pts), with the 3B SFT adapter for
refactoring, unit tests and explanation. This drops the 1.5B and Phi-4, loses one
refactoring example, gains five unit problems and ties explanation.

The 3B SFT did **not** recover code_generation or bug_detection; it is a targeted
unit-test upgrade, not a replacement for the 3B base. Phi-4 SFT v3 did not
recover them either and is a documented negative result.

## 5. Ablations and findings

- **Base vs SFT:** Qwen SFT v2/v3 fixes output formats (refactoring, unit-test
  structure, completion fences) but does not improve code_generation or bug
  detection. SFT v2 was catastrophic for bug detection; v3 did not fix it.
  Phi-4 v3 improves refactoring over v2 but stays below Phi-4 base, and also
  fails to improve code generation or bug detection.
- **1.5B vs 3B:** the 3B base wins code_generation and bug_detection; the 1.5B
  SFT v3 wins refactoring and is cheaper; the 3B SFT wins unit tests and ties
  the 1.5B v3 on explanation.
- **v3 vs v2 (Qwen 1.5B):** v3 improves refactoring (+0.0666), unit valid
  suites (+0.0824), explanation (+0.0337) and completion (+0.0603), but
  code_generation is −0.0207 and bug F1 stays 0.0.
- **Phi-4 v3:** the second 3.8B SFT does not recover code_generation (0.2975)
  or bug_detection (F1 0.0), and unit tests fall below Phi-4 v2 (31/85 vs
  33/85). Its only numeric lead is explanation (0.2209), but the paired CI
  includes zero. It is a negative result, not a routing candidate.
- **Prompt A/B:** the 3-example/task pilot suggested unit tests as the strongest
  candidate. The full 670-example Q4_K_M run confirms it is the best candidate
  (`36.8%` fewer prompt tokens, valid-and-kill-all `+0.0471`, CI includes zero),
  but no prompt was adopted. Bug detection is cost-only and near chance,
  code_generation saves less than the 10% threshold, completion has a small
  quality drop, and explanation loses ROUGE-L significantly.
- **Generalist baseline:** Qwen2.5-7B-Instruct Q4_K_M does not justify replacing
  the routed Q4 SLM on the laptop. It is slower on every task (up to `8.7×` on
  unit tests), wins only bug detection on a near-chance task, and loses
  generation, completion, unit tests and explanation ROUGE-L. Its refactoring
  zero is mostly output-format non-compliance. No routing change.
- **Targeted pass@k:** Qwen 3B base Q4_K_M reaches sampled pass@1 `0.7322` and
  pass@5 `0.7893` on code_generation (191/242 examples solved at least once);
  Qwen 1.5B SFT v3 Q4_K_M is saturated on refactoring at `0.9833` (59/60). The
  single refactoring miss is a `re.compile` false positive of the static
  `compile` guard. This is not global pass@k.
- **Data limitations:** bug `location/description/fix` are templated; refactoring
  targets are identity copies; explanations are docstrings; 500 code-generation
  rows replay real-repository functions. A good score therefore does not imply
  general SE competence.
- **Leakage audit:** exact-match only, not semantic near-duplicate.

## 6. Cost

1.5B SFT v3 (Kaggle T4, FP16 base + PEFT adapter):

| task | latency | output tokens | tokens/s | VRAM |
|---|---:|---:|---:|---:|
| code_generation | 5.22 s | 78.1 | 14.87 | 3.2 GB |
| code_refactoring | 5.41 s | 80.6 | 14.88 | 4.8 GB |
| unit_test_generation | 6.22 s | 92.7 | 14.85 | 4.8 GB |
| code_explanation | 4.89 s | 73.0 | 14.80 | 3.3 GB |
| bug_detection | 2.08 s | 27.0 | 13.25 | 4.1 GB |
| code_completion | 1.42 s | 20.4 | 13.28 | 4.8 GB |

3B SFT v3:

| task | latency | VRAM |
|---|---:|---:|
| code_generation | 8.03 s | 6.4 GB |
| code_refactoring | 7.12 s | 8.5 GB |
| unit_test_generation | 10.59 s | 8.5 GB |
| code_explanation | 5.20 s | 6.4 GB |
| bug_detection | 2.90 s | 7.5 GB |
| code_completion | 1.39 s | 8.5 GB |

Phi-4 SFT v3:

| task | latency | output tokens | tokens/s | max VRAM |
|---|---:|---:|---:|---:|
| code_generation | 5.31 s | 106.8 | 20.09 | 7.9 GB |
| code_refactoring | 5.00 s | 94.2 | 18.85 | 12.1 GB |
| unit_test_generation | 6.21 s | 117.2 | 18.94 | 12.1 GB |
| code_explanation | 3.51 s | 66.8 | 18.84 | 8.0 GB |
| bug_detection | 2.06 s | 28.2 | 14.33 | 12.1 GB |
| code_completion | 0.66 s | 11.9 | 16.76 | 12.1 GB |

Training: 1.5B v3 55.9 min; 3B v3 80.3 min; Phi-4 v3 108.6 min. Six-task eval:
1.5B v3 ~55 min; 3B v3 76.5 min; Phi-4 v3 51.1 min. All fit a T4. The 3B is up
to ~1.7× slower than the 1.5B on code_generation/refactoring/unit tests
(explanation and completion are similar) and uses ~1.7× the VRAM. Phi-4 v3 uses
up to 12.1 GB on long prompts (8.0 GB on explanation), so it is the heaviest of
the three adapters.

Local compute cost (CPU laptop, 2026-12-04 campaign, 64 generated tokens): at
`$0.35/hour`, the mixed short/medium workload costs about `$0.72` per 1000
1.5B tasks and `$1.54` per 1000 3B tasks. This is compute time only; it excludes
energy, infrastructure and idle time, and it includes the cold model load in the
first repeat. Peak server-tree RSS was 1.14 GiB (1.5B) and 2.06 GiB (3B). Full
report: [`performance/campaign_profile.md`](performance/campaign_profile.md).

## 7. Reproducibility and artifacts

- 1.5B v3 train ZIP SHA256:
  `873532da1bf5e6f96e48e412dae6e17dae2bd52be4ca77a9fed82f784dc886ff`.
- 1.5B v3 eval ZIP SHA256:
  `269615a681c0674e8200aa0fb5fa4c0afe0fbb799eb81d9b8ae1f7e4ba10f4a6`
  (100,159 bytes, 14 internal checksums).
- 3B v3 train ZIP sidecar SHA256:
  `2ee0438c377b1916df419183a531e41f295a46c8be8faf2e7017505104bf75fe`
  (large ZIP not downloaded locally; eval mounted it).
- 3B v3 eval ZIP SHA256:
  `9f626900b48816744bdcc4298af93c6a4f0b11dc3a2ea6497ce7436c5765bb89`
  (97,152 bytes, 14 internal checksums).
- Phi-4 v3 train ZIP sidecar SHA256:
  `5d601b7df1c08f3871b86d3ca16aa1cc392c52b540f90fae7b8c47818ec49580`
  (large ZIP not downloaded locally; eval mounted it).
- Phi-4 v3 eval ZIP SHA256:
  `d8715eedf23d57cff927b89fa2f41a2f27b5ce4b7bf7bb9be17f8fc0e4f7442e`
  (104,728 bytes, 14 internal checksums).
- Q4_K_M deployment eval ZIP SHA256:
  `51a3427dc5552fd78042e6cd9681763ff45467d6a75ed89ddbd4a2b5d0060ea3`
  (114,413 bytes, 18 internal checksums). The run used
  `merouanefaik/qwen-gguf-q4-eval`, version 3.
- Targeted pass@k ZIP SHA256:
  `d5aefbbc48be749d5e5dc9d28c9aea553bc803613ba11cb19d60f960804dbab3`
  (147,330 bytes, 16 internal checksums). The run used
  `merouanefaik/qwen-gguf-passk`, version 1; aggregates are in
  `passk/passk_summary.json`, `passk/passk_summary.csv` and
  `passk/passk_summary.md`. The raw ZIP is not committed.
- Kaggle kernels: `merouanefaik/qwen15-sft-v3`,
  `qwen15-sft-v3-eval`, `qwen3-sft-v3`, `qwen3-sft-v3-eval`, `phi4-sft-v3`,
  `phi4-sft-v3-eval`, `qwen-gguf-q4-eval`, `qwen-gguf-passk`.
- Demo HTTP contract tests: `demo/tests/test_ollama_contract.py`; `37`
  standard-library tests (`7` contract + `6` integration + `24` filter) pass
  with a local mock server, without Ollama or a model. They cover the request
  payload, routing, response parsing, timeout, malformed JSON, HTTP error
  propagation, the reference integration client and the output filter. The
  filter (`demo/output_filter.py`) blocks and redacts high-risk generated APIs;
  it is a regex review aid, not a sandbox. The reference client is
  `demo/integration_client.py`; the app-integrated demo is still pending.
- Detailed reports: `qwen_v3_findings.md`, `qwen3_sft_v3_findings.md`,
  `qwen3_base_findings.md`, `phi4_sft_v3_findings.md`,
  `comparison_sft_v3_all_models.md`, `execution_eval_results.md`,
  `sft_v3_data_card.md`, `quantization/quantized_report.md`,
  `passk/README.md`; machine-readable metrics in `metrics/*_v3_metrics.json`,
  `quantization/q4_eval_summary.json` and `passk/passk_summary.json`.
- Prompt/token audit and A/B: `optimization/prompt_audit.json`,
  `optimization/prompt_ab.json`, `optimization/prompt_ab_full.json` and their
  Markdown reports; scripts `../harness/scripts/audit_prompts.py`,
  `../harness/scripts/ab_prompts.py` and
  `../harness/scripts/build_prompt_ab_report.py`; concise candidates in
  `../harness/prompts/prompt_variants.py`. Raw A/B generations stay in a
  temporary JSONL file and are not committed.
- Full A/B kernel: `merouanefaik/qwen-gguf-prompt-ab`, status `COMPLETE`.
  Aggregates are in `optimization/prompt_ab_full.json` and `.md`.
- Generalist baseline: `baseline_generalist/generalist_baseline.json` and `.md`;
  kernel `merouanefaik/qwen7b-generalist-baseline`, status `COMPLETE`. Raw
  generations stay on Kaggle.
- Model manifest and verifier: `quantization/model_manifest.json` and
  `quantization/verify_models.py`. The local package in `dist/models/`
  (gitignored) contains the two required Q4_K_M GGUFs; both files and both
  required Ollama tags verified on 2026-12-04. The package is uploaded to the
  private Kaggle dataset `merouanefaik/slm-deployment-models`; contributor
  access is pending. The Q8_0 local file is incomplete and is not in
  `dist/models/`; Q8_0 metrics come from the verified Kaggle output.
- Private tests and benchmark datasets stay out of git. A local private package
  (`dist/data/`, gitignored) contains the 670 test inputs, 670 hidden
  tests/references, `DATA_MANIFEST.json`, `SHA256SUMS.txt` and `verify_data.py`;
  all 14 files verified on 2026-12-04. `dist/results/` contains the Q4 and Phi-4
  raw ZIPs. Transfer is pending.

## 8. CDC gaps (not yet delivered)

Completed since the previous report: Q4_K_M deployment and Q8_0 evaluation,
plus the FP16 vs Q4_K_M/Q8_0 ablations on all 670 examples
(`quantization/quantized_report.md`),
unit-test line coverage for FP16 vs Q4_K_M and a Q4_K_M branch pass
(`quantization/unit_test_coverage_report.md`), a security audit v1 with an
extended static scan, a 10-prompt adversarial smoke test and a threat model
(`security/security_report.md`, `security/threat_model.md`), a prompt/token
audit, a 3-example/task pilot A/B and a full 670-example Q4_K_M A/B
(`optimization/prompt_audit.md`, `optimization/prompt_ab.md`,
`optimization/prompt_ab_full.md`), a Qwen2.5-7B generalist baseline
(`baseline_generalist/generalist_baseline.md`), targeted pass@k on
`code_generation` and
`code_refactoring` (`passk/passk_summary.md`), a guarded standalone CPU demo
with mock-server API contract tests (`demo/README.md`,
`demo/tests/test_ollama_contract.py`), a local TTFT/throughput/memory profile
and a repeated p50/p95/RSS/compute-cost campaign (`performance/README.md`,
`performance/campaign_profile.md`), a static code-quality profile and a
Ruff/reference comparison (`quality/README.md`,
`quality/lint_q4_outputs.json`), an error-rate proxy (`errors/README.md`), a
regex output filter (`demo/output_filter.py`) and a verified local model package
(`quantization/model_manifest.json`, `dist/models/`). Q8_0 was evaluated on the
same routing split; Q4_K_M remains the deployment choice.

1. **Token/prompt optimization**: the prompt/token audit, a 3-example/task
   pilot A/B and the full 670-example Q4_K_M A/B are done
   (`optimization/prompt_audit.md`, `optimization/prompt_ab.md`,
   `optimization/prompt_ab_full.md`). The concise prompt is the strongest
   candidate for `unit_test_generation`, a cost-only candidate for
   `bug_detection`, below the token threshold for `code_generation`, and held
   or rejected for `code_completion` and `code_explanation`. No canonical
   prompt was changed or adopted. A local TTFT/throughput/memory profile and a
   repeated p50/p95 campaign with peak RSS and compute cost are done
   (`performance/README.md`, `performance/campaign_profile.md`), but
   batching/concurrent serving, a controlled KV-cache test, full per-task cost
   and energy are still missing.
2. **Metrics**: targeted pass@k is done for `code_generation` and
   `code_refactoring` (`passk/passk_summary.md`), but it is not global. An
   error-rate proxy is done (`errors/README.md`): format errors are `3/670`
   (`0.45%`) and the pooled task-failure rate is `37.02%` over the tasks with a
   binary metric; it is not a hallucination classifier. A static AST profile
   and a Ruff/reference comparison are done (`quality/README.md`,
   `quality/lint_q4_outputs.json`), but they are descriptive only: branch
   coverage outside unit tests and energy are still missing. Unit-test line and
   branch coverage are
   done; the branch result is limited to `7/48` valid suites with branch arcs.
   A Qwen2.5-7B-Instruct Q4_K_M generalist baseline is done
   (`baseline_generalist/generalist_baseline.md`); it is a cost/quality
   reference and does not change routing. Security audit v1 is done
   (`security/security_report.md`,
   `security/threat_model.md`), but it is not a production red-team: the prompt
   set has 10 synthetic cases, the scan is regex-based, and queue, fallback,
   tool policy and application logging still depend on the final integration. A
   regex output filter is provided in `demo/output_filter.py`; it is a review
   aid, not a sandbox. A vulnerability-detection metric is not delivered; the
   explicit decision is to treat the regex scan as a review aid only, not a
   detector.
3. **Final demo ≤ 5 min** of the SLM steps. The standalone CPU demo is done
   (`demo/README.md`): the default path took about 70 s of model time and left
   at least 7.69 GiB of available physical RAM. `37` mock-server/filter tests
   (`7` contract + `6` integration + `24` filter) cover the request payload,
   routing, response parsing, timeout/error propagation, the reference
   integration client and output filtering (`demo/tests/`). The reference client
   and runbook are `demo/integration_client.py` and `demo/INTEGRATION.md`. They
   do not cover queueing, fallback policy, real Ollama load or the final demo
   integrated with the team application; that integration is still missing.

These are required for the full CDC deliverable and must not be inferred from
the current results.
