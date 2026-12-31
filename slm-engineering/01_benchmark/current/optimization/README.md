# Prompt and token optimization

This directory contains the local prompt/token audit, the pilot A/B and the
full 670-example Kaggle A/B of the current prompts against concise variants.
The full A/B is the adoption evidence; the pilot is only a smoke test.

## Reports

- [`prompt_audit.md`](prompt_audit.md) and
  [`prompt_audit.json`](prompt_audit.json): prompt sizes, local Ollama token
  counts and full-run Q4_K_M token/latency means.
- [`prompt_ab.md`](prompt_ab.md) and [`prompt_ab.json`](prompt_ab.json): pilot
  current-vs-concise comparison with task-specific quality checks.
- [`prompt_ab_full.md`](prompt_ab_full.md) and
  [`prompt_ab_full.json`](prompt_ab_full.json): full 670-example Q4_K_M A/B on
  Kaggle T4, with paired bootstrap confidence intervals and per-task decisions.
- [`kaggle/qwen_gguf_prompt_ab/`](kaggle/qwen_gguf_prompt_ab/): full 670-example
  Q4_K_M A/B kernel, generator and runbook. The aggregate
  `prompt_ab_full.md`/`.json` report is built by
  `../../harness/scripts/build_prompt_ab_report.py` after the Kaggle run.

## Audit method

The audit samples a small deterministic set per task: random examples plus the
largest inputs, then calls the routed Q4_K_M Ollama tag with `num_predict=1` to
read `prompt_eval_count`. It also reports the existing full-run Q4_K_M input and
output token means. The sample is intentionally small; it locates expensive
tasks, not quality differences.

The local laptop is a 2-core/4-thread AMD Ryzen 3 3250U with 19.2 GB of physical
memory. Local prompt-eval latency is therefore much higher than the Kaggle T4
numbers and is reported separately.

## Concise prompt variants

The candidates are in
[`../../harness/prompts/prompt_variants.py`](../../harness/prompts/prompt_variants.py).
They keep the output contracts but remove repeated wording. The canonical
prompts in `prompt_registry.py` are unchanged.

## A/B method

The A/B script generates a small random sample with the current and concise
prompts, then scores it with the existing task-specific checks:

- `code_generation` and `code_refactoring`: sandbox against private reference
  tests;
- `unit_test_generation`: validity on the canonical solution plus mutant kill;
- `bug_detection`: JSON parse and `has_bug` accuracy/F1;
- `code_completion`: whitespace-insensitive exact match and edit similarity;
- `code_explanation`: required-heading compliance and output length.

`code_explanation` has no semantic score here; heading compliance is only a
guardrail, not a correctness claim.

Raw generations go to a temporary JSONL file and are not committed. They may
contain private benchmark input.

## Pilot result

The 3-example/task pilot completed `36/36` generations without errors. The
clearest candidate is `unit_test_generation`: prompt tokens `209.3 -> 127.3`,
output tokens `216.7 -> 86.3`, latency `31.2 -> 12.8 s`, and valid-and-kill-all
suites `0.333 -> 1.0`. `code_generation`, `bug_detection` and
`code_refactoring` are cost-only candidates because their quality guardrail is
saturated or too weak. `code_completion` is rejected (edit similarity
`0.405 -> 0.255`) and `code_explanation` is rejected (output `58.7 -> 84.0`
tokens and latency `+1.3 s`). See [`prompt_ab.md`](prompt_ab.md) for the table.

No canonical prompt was changed. The pilot is too small to justify adoption.

## Full A/B result (Kaggle T4, Q4_K_M)

The full A/B ran all `670` examples under both variants on the routed Q4_K_M
profiles: 3B base for `code_generation`, `bug_detection` and `code_completion`;
1.5B SFT v3 for `code_refactoring`, `code_explanation` and
`unit_test_generation`. It completed with `0` generation errors and `0`
truncated inputs.

Deltas are concise minus current. Negative token/latency deltas are savings;
positive quality deltas favour the concise prompt.

| Task | Prompt tokens Δ | Output tokens Δ | Latency Δ s | Primary quality Δ (95% CI) | Decision |
|---|---:|---:|---:|---|---|
| `code_generation` | -17.0 (-9.4%) | +11.9 | +0.144 | pass@1 +0.0041 [-0.0207, 0.0331] | `hold_small_token_saving` |
| `bug_detection` | -72.0 (-10.7%) | -12.1 | -0.150 | accuracy 0.0000 [-0.1300, 0.1300] | `candidate_adopt` |
| `code_completion` | -41.0 (-31.5%) | -0.6 | -0.008 | exact -0.0241 [-0.0602, 0.0000] | `hold_small_quality_drop` |
| `code_refactoring` | -55.0 (-27.1%) | -6.0 | -0.047 | pass@1 -0.0167 [-0.0500, 0.0000] | `candidate_adopt` |
| `code_explanation` | -58.0 (-21.2%) | +7.3 | +0.048 | headings 0.0000 [0.0000, 0.0000] | `reject_output_cost_increase` |
| `unit_test_generation` | -82.0 (-36.8%) | -4.2 | -0.027 | valid+kill +0.0471 [-0.0235, 0.1176] | `candidate_adopt` |

The strongest quality signal is `unit_test_generation`: prompt tokens fall
`36.8%`, output tokens and latency also fall, and valid-and-kill-all rises
`0.5059 -> 0.5529` (valid suites `0.5647 -> 0.6235`), though the paired CI still
includes zero. `bug_detection` is cost-only: both variants are near chance
(`0.49` accuracy) with a wide CI. `code_generation` saves less than the 10%
prompt-token threshold. `code_completion` has a small exact-match and edit
similarity drop. `code_explanation` keeps heading compliance at `1.0` but its
ROUGE-L falls significantly (`0.2123 -> 0.1895`, CI `[-0.0335, -0.0129]`) and
output grows `11.3%`.

No canonical prompt was adopted. The `candidate_adopt` labels are decision aids,
not an automatic switch. The canonical prompts remain frozen for the demo; a
routing/prompt change would need a separate decision and an integration check.
Full table and method: [`prompt_ab_full.md`](prompt_ab_full.md).

## Adoption rule

A concise variant is only a candidate if a larger A/B on the full task sample
shows:

- a meaningful prompt-token reduction (target at least 10% on the task);
- no quality regression beyond the task's noise (for example, a paired CI that
  includes zero, or an absolute delta no worse than -0.02 on a large sample);
- no increase in output length or latency;
- no format or safety regression.

For tasks where the quality check is saturated (for example, refactoring),
quality has little headroom; the token and latency deltas still need a larger
sample before adoption.

## Safety settings

The earlier unconstrained audit loaded two Ollama runners and the local server
restarted. The safe runs use:

- `num_ctx=4096` (the model default is 8192);
- `num_thread=2` on the 4-thread CPU;
- `keep_alive=30s`, then explicit unload between tasks;
- one model at a time;
- a pause between calls;
- an abort if free physical memory drops below 3 GB.

One largest `bug_detection` sample still timed out at the original 300 s limit;
the audit reports that the observed maximum is a lower bound. The A/B pilot uses
random samples only and a 600 s call timeout.

## Reproduction

```powershell
python slm-engineering/01_benchmark/harness/scripts/audit_prompts.py `
  --sample-per-task 2 --largest-per-task 1 `
  --num-ctx 4096 --num-thread 2 --keep-alive 30s --pause 1 `
  --min-free-gb 3 --timeout 600 `
  --output-json slm-engineering/01_benchmark/current/optimization/prompt_audit.json `
  --output-md slm-engineering/01_benchmark/current/optimization/prompt_audit.md

python slm-engineering/01_benchmark/harness/scripts/ab_prompts.py `
  --sample-per-task 3 --largest-per-task 0 `
  --num-ctx 4096 --num-thread 2 --keep-alive 30s --pause 1 `
  --min-free-gb 3 --timeout 600 `
  --raw-jsonl "$env:TEMP\prompt_ab_raw.jsonl" `
  --output-json slm-engineering/01_benchmark/current/optimization/prompt_ab.json `
  --output-md slm-engineering/01_benchmark/current/optimization/prompt_ab.md
```

The raw path is a temporary location, not a repository path.
