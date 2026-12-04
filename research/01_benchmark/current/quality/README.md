# Static code-quality profile

**Status:** static profile of the final Q4_K_M routing outputs. This is not a
correctness score, not a pass@k run and not a model-execution run. Generated code
was parsed with Python's `ast`; it was not executed here.

## Data provenance

The JSONL outputs are the Q4_K_M evaluation outputs from Kaggle kernel
`merouanefaik/qwen-gguf-q4-eval`. Only the six small result files were downloaded
for local analysis; model weights and raw outputs are not stored in this
repository.

| Label | Model | Quantization | Run ID | Tasks used |
|---|---|---|---|---|
| `qwen3_base_q4` | Qwen2.5-Coder-3B-Instruct | Q4_K_M | `qwen3_gguf_full_20261202-235750_327d39512305_dc52a828` | `code_generation` (242) |
| `qwen15_sft_v3_q4` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M | `qwen15_gguf_full_20261203-000828_327d39512305_79266ec6` | `code_refactoring` (60), `unit_test_generation` (85) |

Model SHA256 values are kept in
[`code_quality.json`](code_quality.json).

## Method

- Extract the first fenced Python block with the same helper as the execution
  evaluator; strip the trailing `### Changes` marker.
- Parse with `ast.parse`; count a syntax failure if parsing fails.
- Count non-blank lines, functions, function length and classes.
- Approximate cyclomatic complexity from AST decision nodes (`if`, loops,
  `try`, `match`, boolean operators, comprehensions). This is a descriptive
  approximation, not a linter score.
- Compute the fraction of functions with a docstring.
- For unit tests, count `test_*` functions, `assert` statements, `pytest.raises`
  calls and pytest imports.
- Aggregate only; the JSON contains no generated code.

The script runs on saved outputs, so it uses no GPU and no model inference.

## Results

### Code generation and refactoring

| Task | Label | n | Syntax OK | Non-blank lines (mean) | Functions (mean) | Function length (mean) | Function length (max) | Complexity (mean) | Complexity (max) | Docstring rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `code_generation` | `qwen3_base_q4` | 242 | 99.59% | 12.32 | 1.10 | 12.66 | 48 | 3.29 | 14 | 49.0% |
| `code_refactoring` | `qwen15_sft_v3_q4` | 60 | 100.00% | 4.18 | 1.03 | 3.88 | 19 | 2.12 | 6 | 0.0% |

### Unit-test generation

| Label | n | Syntax OK | Test functions (mean) | Asserts (mean) | `pytest.raises` (mean) | Imports pytest |
|---|---:|---:|---:|---:|---:|---:|
| `qwen15_sft_v3_q4` | 85 | 98.82% | 0.99 | 2.96 | 0.00 | 0.0% |

## Interpretation

- Syntax validity is high for all three tasks: 241/242 code-generation outputs
  and 84/85 unit-test outputs parse; all 60 refactoring outputs parse. Syntax
  validity is necessary but does not imply correctness: code-generation pass@1
  is still 0.7397 and unit-test valid-suite rate is 0.5647.
- Code-generation outputs are longer and more varied than refactoring outputs:
  mean 12.3 non-blank lines, complexity 3.29, and docstrings in about half of the
  generated functions.
- Refactoring outputs are very small: mean 4.18 non-blank lines, mean function
  length 3.88, no docstrings. This is consistent with the observed identity/no-op
  behaviour of the 1.5B SFT model. A high behaviour-preservation pass@1 (0.9833)
  therefore does not mean the refactoring is useful or well documented.
- Generated unit tests are simple: about one test function and three `assert`
  statements per output, with no `pytest.raises` usage. Error paths and setup
  are likely under-covered. This matches the earlier valid-suite and mutation
  results, not a claim that the tests are strong.
- Static metrics are descriptive only. Low complexity can be good; here a very
  low refactoring complexity partly reflects short or unchanged code. Do not use
  this table as a standalone quality ranking.

## Reproduce

```powershell
# Restore only the result JSONL files from the Kaggle output.
kaggle kernels output merouanefaik/qwen-gguf-q4-eval `
  -p "$env:TEMP\q4_eval_jsonl" `
  --file-pattern "results/quantization/.*\.jsonl$"

$base = Join-Path $env:TEMP "q4_eval_jsonl\results\quantization"
$q3 = Get-ChildItem -Directory "$base\qwen3_gguf" | Select-Object -First 1 -ExpandProperty FullName
$q15 = Get-ChildItem -Directory "$base\qwen15_gguf" | Select-Object -First 1 -ExpandProperty FullName

python research\01_benchmark\current\quality\analyze_code_quality.py `
  --run-dir $q3 --run-dir $q15 `
  --labels qwen3_base_q4 qwen15_sft_v3_q4 `
  --tasks code_generation code_refactoring unit_test_generation `
  --output-json research\01_benchmark\current\quality\code_quality.json
```

## Limitations

- AST-based only: no `ruff`, `pylint`, `mypy` or `radon`; no branch coverage, no
  type checking and no runtime profiling.
- Complexity is an approximation; nested functions and boolean expressions can
  inflate it.
- Only the first fenced block is analysed. Outputs with several blocks or prose
  are under-represented.
- No reference-code comparison. The profile does not say whether generated code
  is better or worse than the canonical solution, only what shape it has.
- No FP16-versus-Q4 comparison: only Q4 outputs were available locally.
- Only three tasks are covered. `bug_detection`, `code_completion` and
  `code_explanation` are not included.

The next quality step should be a reference-aware or linter-based comparison, not
more of the same structural counts. Any new dependency needs explicit approval.

Output format and task failures are reported separately as an error-rate proxy
in [`../errors/`](../errors/). That proxy is not a quality ranking either.
