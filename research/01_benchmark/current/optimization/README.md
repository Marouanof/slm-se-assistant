# Prompt and token optimization

This directory contains the local prompt/token audit and the pilot A/B of the
current prompts against concise variants. It is not a replacement for the full
670-example Kaggle evaluation.

## Reports

- [`prompt_audit.md`](prompt_audit.md) and
  [`prompt_audit.json`](prompt_audit.json): prompt sizes, local Ollama token
  counts and full-run Q4_K_M token/latency means.
- [`prompt_ab.md`](prompt_ab.md) and [`prompt_ab.json`](prompt_ab.json): pilot
  current-vs-concise comparison with task-specific quality checks.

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
python research/01_benchmark/harness/scripts/audit_prompts.py `
  --sample-per-task 2 --largest-per-task 1 `
  --num-ctx 4096 --num-thread 2 --keep-alive 30s --pause 1 `
  --min-free-gb 3 --timeout 600 `
  --output-json research/01_benchmark/current/optimization/prompt_audit.json `
  --output-md research/01_benchmark/current/optimization/prompt_audit.md

python research/01_benchmark/harness/scripts/ab_prompts.py `
  --sample-per-task 3 --largest-per-task 0 `
  --num-ctx 4096 --num-thread 2 --keep-alive 30s --pause 1 `
  --min-free-gb 3 --timeout 600 `
  --raw-jsonl "$env:TEMP\prompt_ab_raw.jsonl" `
  --output-json research/01_benchmark/current/optimization/prompt_ab.json `
  --output-md research/01_benchmark/current/optimization/prompt_ab.md
```

The raw path is a temporary location, not a repository path.
