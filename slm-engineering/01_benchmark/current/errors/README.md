# Error-rate proxy

**Status:** complete. Descriptive profile of the saved Q4_K_M routing outputs.
No new model run, no GPU and no execution of generated code.

The CDC asks for a "hallucination/error rate". There is no automatic
hallucination detector for these six tasks, so this directory reports two
separate, reproducible proxies instead of inventing a single score:

- **format error**: the output was unusable (empty output, compile/syntax
  failure, invalid JSON, missing required headings);
- **task failure**: the output was usable but did not satisfy the task metric
  (pass@1, valid unit-test suite, exact match, bug-detection accuracy).

The two rates are not interchangeable across tasks and are never summed into a
"hallucination score". The per-task rates are in
[`error_rates.md`](error_rates.md); the machine-readable aggregates are in
[`error_rates.json`](error_rates.json).

## Data provenance

The JSONL outputs are the Q4_K_M evaluation outputs from Kaggle kernel
`merouanefaik/qwen-gguf-q4-eval`. Only the small result files were downloaded
locally; raw generations and model weights are not stored in this repository.

| Label | Model | Quantization | Run ID | Tasks |
|---|---|---|---|---|
| `qwen3_base_q4` | Qwen2.5-Coder-3B-Instruct | Q4_K_M | `qwen3_gguf_full_20261202-235750_327d39512305_dc52a828` | `code_generation`, `bug_detection`, `code_completion` |
| `qwen15_sft_v3_q4` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M | `qwen15_gguf_full_20261203-000828_327d39512305_79266ec6` | `code_refactoring`, `unit_test_generation`, `code_explanation` |

Model SHA256 values are recorded in [`error_rates.json`](error_rates.json).

## Method

- Read each `*_results.jsonl` with the same loader as the execution evaluator.
- Use only the evaluator signals already stored in `eval`:
  - `code_generation` / `code_refactoring`: `compile_ok`, `executed`,
    `pass@1`, `timed_out`, `changed`;
  - `unit_test_generation`: `syntax_ok`, `valid_suite`, `n_tests`,
    `mutants_killed`, `n_mutants`;
  - `bug_detection`: `parse_ok`, `tp`, `fp`, `fn`, `tn`, `pred`, `truth`;
  - `code_completion`: `exact_match`, `edit_similarity`, `pred`;
  - `code_explanation`: `headings_ok`, `rouge_l`.
- Count `input_truncated` and empty outputs separately.
- Aggregate only; no generated code is written to the output JSON.

## Results

| Task | Label | n | Format errors | Format error rate | Primary metric | Primary value | Task failure rate |
|---|---|---:|---:|---:|---|---:|---:|
| `code_generation` | `qwen3_base_q4` | 242 | 1 | 0.41% | `pass@1` | 73.55% | 26.45% |
| `code_refactoring` | `qwen15_sft_v3_q4` | 60 | 0 | 0.00% | `pass@1` | 98.33% | 1.67% |
| `unit_test_generation` | `qwen15_sft_v3_q4` | 85 | 1 | 1.18% | `valid_suite` | 56.47% | 43.53% |
| `bug_detection` | `qwen3_base_q4` | 100 | 1 | 1.00% | `accuracy` | 49.00% | 51.00% |
| `code_completion` | `qwen3_base_q4` | 83 | 0 | 0.00% | `exact_match` | 30.12% | 69.88% |
| `code_explanation` | `qwen15_sft_v3_q4` | 100 | 0 | 0.00% | `headings_ok` | 100.00% | — |
| **all** | — | **670** | **3** | **0.45%** | — | — | **37.02%** |

The pooled task-failure rate covers the 570 examples with a binary primary
metric. `code_explanation` is excluded because ROUGE-L has no binary failure
threshold.

## Reading the numbers

- Hard format failures are rare: `3/670` (`0.45%`) across the routed Q4 profile.
  They are one compile/syntax failure in code generation, one in unit tests and
  one invalid JSON in bug detection.
- `code_completion` has a high task-failure rate because exact match is a strict
  metric, not because the outputs are malformed (format error rate `0.00%`).
- `bug_detection` is near chance (`49.00%` accuracy) with `1` parse error; the
  confusion matrix is in [`error_rates.md`](error_rates.md).
- `code_explanation` has perfect heading compliance, but that is a format
  guardrail; ROUGE-L is the quality signal (`0.2123`).
- The two execution guard flags are the known `forbidden_call:eval`
  (`HumanEval_160`, true positive) and `forbidden_call:compile`
  (`re.compile`, known false positive of the static guard).

## Limitations

- This is a proxy built from existing evaluator signals, not a hallucination
  classifier.
- Task failure rates are task-specific and not comparable across tasks.
- Only Q4_K_M outputs were available locally; FP16 and other models are not in
  this table.
- Raw outputs are not committed. The aggregates are reproducible from the
  Kaggle result JSONL files.

## Reproduce

```powershell
# Restore only the result JSONL files from the Kaggle output.
kaggle kernels output merouanefaik/qwen-gguf-q4-eval `
  -p "$env:TEMP\q4_eval_jsonl" `
  --file-pattern "results/quantization/.*\.jsonl$"

$base = Join-Path $env:TEMP "q4_eval_jsonl\results\quantization"
$q3 = Get-ChildItem -Directory "$base\qwen3_gguf" | Select-Object -First 1 -ExpandProperty FullName
$q15 = Get-ChildItem -Directory "$base\qwen15_gguf" | Select-Object -First 1 -ExpandProperty FullName

python slm-engineering\01_benchmark\current\errors\analyze_error_rates.py `
  --run-dir $q3 --run-dir $q15 `
  --labels qwen3_base_q4 qwen15_sft_v3_q4 `
  --output-json slm-engineering\01_benchmark\current\errors\error_rates.json `
  --output-md slm-engineering\01_benchmark\current\errors\error_rates.md
```
