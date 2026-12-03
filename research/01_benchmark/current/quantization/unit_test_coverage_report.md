# Unit-test coverage - generated tests

Line coverage of the private canonical solution by the model-generated
unit tests. Coverage is measured only for suites that pass on the canonical
solution; invalid suites count as 0% in `coverage_mean_all` and are excluded
from `coverage_mean_valid`.

A separate Q4_K_M pass with `--branch` measures branch coverage on the same
valid suites. Branch coverage has a much smaller denominator because most MBPP+
canonical solutions are branchless; it is reported separately and is not a
model-level branch score.

| Run | n | Valid suites | Valid rate | Coverage measured | Mean coverage (valid) | Median (valid) | Full coverage | Mutation kill (aggregate, valid) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `fp16` | 85 | 46 | 54.1% | 46 | 97.6% | 100.0% | 42 | 92.9% |
| `q4_k_m` | 85 | 48 | 56.5% | 48 | 98.5% | 100.0% | 45 | 90.8% |

## FP16 vs Q4_K_M

| Metric | FP16 | Q4_K_M | Delta |
|---|---:|---:|---:|
| Valid suite rate | 54.1% | 56.5% | +2.35 pp |
| Mean coverage (valid) | 97.6% | 98.5% | +0.86 pp |
| Mean coverage (all) | 52.8% | 55.6% | +2.78 pp |
| Full-coverage suites | 42 | 45 | +3 |
| Mutation kill (aggregate, valid) | 92.9% | 90.8% | -2.03 pp |

## Interpretation

Q4_K_M produces two more valid suites than FP16 (`48/85` vs `46/85`) and a
slightly higher mean line coverage on valid suites (`98.5%` vs `97.6%`). The
conservative all-problem mean also improves (`55.6%` vs `52.8%`) because two
additional problems receive a valid suite.

The mutation-kill aggregate moves in the opposite direction: `99/109` (`90.8%`)
for Q4_K_M vs `104/112` (`92.9%`) for FP16. The difference is about two
percentage points and is not a routing signal. It is consistent with
quantization changing individual failure modes, not with a clear quality win or
loss.

Line coverage is high because the MBPP+ canonical solutions are short. The
median is `100%` for both runs, so mutation kill remains the more discriminative
unit-test metric. The coverage result does not justify changing the laptop
routing.

## Coverage gaps

The following valid suites cover less than 100% of the canonical solution. The
missing lines are real branches, not measurement noise.

| Run | Problem | Function | Coverage | Missing lines | Gap |
|---|---|---|---:|---|---|
| FP16 | `mbpp_plus__589` | `perfect_squares` | 66.7% | 4, 6, 8 | swap and negative-input branches |
| FP16 | `mbpp_plus__113` | `check_integer` | 71.4% | 4, 7 | empty input and sign branch |
| FP16 | `mbpp_plus__129` | `magic_square_test` | 72.7% | 8, 11, 14 | column, diagonal and anti-diagonal failure branches |
| FP16 | `mbpp_plus__602` | `first_repeated_char` | 80.0% | 5 | no-repeat `return None` path |
| Q4_K_M | `mbpp_plus__113` | `check_integer` | 71.4% | 4, 7 | empty input and sign branch |
| Q4_K_M | `mbpp_plus__129` | `magic_square_test` | 72.7% | 8, 11, 14 | column, diagonal and anti-diagonal failure branches |
| Q4_K_M | `mbpp_plus__244` | `next_Perfect_Square` | 83.3% | 4 | negative-input branch |

## Branch coverage (Q4_K_M)

`coverage.py --branch` was run on the same Q4_K_M generated suites. Only valid
suites with at least one branch arc are included in the branch denominator.

| Run | n | Valid suites | Branch-measured suites | Branches | Covered | Aggregate | Mean (valid) | Median (valid) | Full-branch suites |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `q4_k_m` | 85 | 48 | 7 | 32 | 26 | 81.25% | 80.36% | 100.0% | 4 |

| Problem | Branches | Covered | Branch coverage |
|---|---:|---:|---:|
| `mbpp_plus__113` | 4 | 2 | 50.0% |
| `mbpp_plus__129` | 8 | 5 | 62.5% |
| `mbpp_plus__244` | 2 | 1 | 50.0% |
| `mbpp_plus__67` | 4 | 4 | 100.0% |
| `mbpp_plus__247` | 6 | 6 | 100.0% |
| `mbpp_plus__602` | 4 | 4 | 100.0% |
| `mbpp_plus__583` | 4 | 4 | 100.0% |

Only `7/48` valid suites contain any branch, so the branch result is based on
`32` arcs from seven problems. Four suites cover every branch; the three
partial suites are the same problems that show line-coverage gaps (`113`, `129`,
`244`). Line coverage is therefore optimistic for branch behaviour: `98.5%` on
valid suites versus `80.4%` mean branch coverage on the branch-measured subset.
The branch sample is too small and too task-specific to change routing; mutation
kill and valid-suite rate remain the primary unit-test metrics. No FP16 branch
pass was run.

## Provenance

- FP16 run: `qwen15_sft_v3_full_20261126-010051_2fcc6d06785f_eaca474f`.
- Q4_K_M run: `qwen15_gguf_full_20261203-000828_327d39512305_79266ec6`.
- Model: Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968`.
- Q4_K_M GGUF SHA256:
  `929417c61f01d1f0338a276528a05c90ade1b1cf7ad9889051f7f4e2d30b955f`.
- Dataset: private `unit_test_generation.jsonl`, 85 MBPP+ problems.
- Scoring: `eval_unit_test_coverage.py` with `coverage.py 7.18.0`, line
  coverage and an opt-in `--branch` pass, CPU only. No model inference is
  performed during coverage scoring.
- Machine-readable summaries: [`unit_test_coverage.json`](unit_test_coverage.json)
  and [`unit_test_branch_coverage.json`](unit_test_branch_coverage.json).

## Notes

- Line coverage and branch coverage are reported separately. Branch coverage is
  limited to the seven valid suites with branch arcs; it is not a full
  branch-coverage audit and does not cover branches outside unit-test
  generation.
- A suite can kill all mutants and still be invalid if it fails on the
  canonical solution; those suites are not credited with coverage.
- The generated tests are executed in the same isolated subprocess sandbox
  as the benchmark; coverage runs are a separate local scoring step.
- Mutation kill is aggregated over valid suites only (`killed / total`). It is
  not the mean over all rows with a rate.
- This report does not run a model and does not claim pass@k.
