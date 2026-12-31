# Code-quality profiles

**Status:** static AST profile and Ruff/reference comparison of the final
Q4_K_M routing outputs. Neither is a correctness score, a pass@k run or an
execution run. Generated code was parsed and linted; it was not executed here.

## Data provenance

The JSONL outputs are the Q4_K_M evaluation outputs from Kaggle kernel
`merouanefaik/qwen-gguf-q4-eval`. Only the six small result files were downloaded
for local analysis; model weights and raw outputs are not stored in this
repository.

| Label | Model | Quantization | Run ID | Tasks used |
|---|---|---|---|---|
| `qwen3_base_q4` | Qwen2.5-Coder-3B-Instruct | Q4_K_M | `qwen3_gguf_full_20261202-235750_327d39512305_dc52a828` | `code_generation` (242) |
| `qwen15_sft_v3_q4` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M | `qwen15_gguf_full_20261203-000828_327d39512305_79266ec6` | `code_refactoring` (60), `unit_test_generation` (85) |

Model SHA256 values are kept in [`code_quality.json`](code_quality.json) and
[`lint_q4_outputs.json`](lint_q4_outputs.json).

## Method

### Static AST profile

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

### Ruff/reference comparison (B7)

- Ruff `0.17.6`, selection `E,F,W,I`, `--isolated --no-cache`, JSON output.
- Extract the same first fenced block; append one trailing newline before
  linting so `W292` is not an extraction artifact.
- Reference code:
  - `code_generation`: the private expected function when it is complete,
    otherwise the public signature/docstring plus the private expected body;
  - `code_refactoring`: the private `original_code` (the code before the
    refactor);
  - `unit_test_generation`: the private hidden reference test module.
- For `unit_test_generation`, `F821` is excluded on both sides because the
  harness supplies the function under test from the canonical solution; the
  test module is not expected to define it.
- Syntax errors are reported separately and excluded from violation totals and
  paired deltas. Empty outputs are also separate.
- No auto-fix is applied and no generated code is executed.

Ruff is a development-only dependency for this comparison. It is not required
by the demo or the inference path.

## Results

### Static AST profile

#### Code generation and refactoring

| Task | Label | n | Syntax OK | Non-blank lines (mean) | Functions (mean) | Function length (mean) | Function length (max) | Complexity (mean) | Complexity (max) | Docstring rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `code_generation` | `qwen3_base_q4` | 242 | 99.59% | 12.32 | 1.10 | 12.66 | 48 | 3.29 | 14 | 49.0% |
| `code_refactoring` | `qwen15_sft_v3_q4` | 60 | 100.00% | 4.18 | 1.03 | 3.88 | 19 | 2.12 | 6 | 0.0% |

#### Unit-test generation

| Label | n | Syntax OK | Test functions (mean) | Asserts (mean) | `pytest.raises` (mean) | Imports pytest |
|---|---:|---:|---:|---:|---:|---:|
| `qwen15_sft_v3_q4` | 85 | 98.82% | 0.99 | 2.96 | 0.00 | 0.0% |

### Ruff/reference comparison

| Task | Pairs | Generated syntax errors | Generated findings | Reference findings | Mean delta (gen-ref) | Gen fewer | Equal | Gen more |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `code_generation` | 242 | 1 | 353 | 484 | -0.544 | 85 | 102 | 54 |
| `code_refactoring` | 60 | 0 | 117 | 117 | 0.000 | 0 | 60 | 0 |
| `unit_test_generation` | 85 | 1 | 56 | 341 | -3.393 | 83 | 0 | 1 |
| **All** | **387** | **2** | **526** | **942** | **-1.081** | **168** | **162** | **55** |

Counts are paired: the two rows with generated syntax errors are excluded from
the violation totals and deltas. Full machine-readable output:
[`lint_q4_outputs.json`](lint_q4_outputs.json); readable report:
[`lint_q4_outputs.md`](lint_q4_outputs.md).

Main `E,F,W` rules:

| Rule | Generated | Reference | Reading |
|---|---:|---:|---|
| `E501` | 109 | 272 | Reference modules are longer; line length is not a correctness signal. |
| `E701` | 0 | 96 | Some MBPP reference functions put statements on one line. |
| `E712` | 30 | 0 | Generated code compares to `True`/`False`; easy style defect. |
| `F401` | 10 | 91 | Reference test modules import more unused names. |
| `W293` | 169 | 49 | Generated code has more whitespace-only lines. |

## Interpretation

### Static profile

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

### Ruff comparison

- Across 387 pairs (385 lintable on both sides), generated outputs have 526
  Ruff findings and references have 942; the mean paired delta is `-1.081`
  findings per file. This does **not** mean the generated code is better: the
  references are not style-optimized and the unit-test references are larger.
- The refactoring result is the clearest signal: 60/60 pairs have identical
  Ruff counts. This is consistent with the identity/no-op outputs. Linting
  cannot distinguish a refactor that did not change the code.
- The unit-test comparison is dominated by reference module size and imports:
  generated tests are much shorter, not necessarily stronger. Use the
  valid-suite and mutation results, not this table alone.
- `code_generation` is mixed: generated outputs have fewer findings on average,
  but 54/241 pairs have more findings than the reference and 1/242 does not
  parse. `E712` (30 findings) is a concrete generated-code style defect.
- Ruff checks style and static errors, not behaviour, test strength, security or
  API compatibility. Read this with the execution metrics, not instead of them.

## Reproduce

```powershell
# Restore only the result JSONL files from the Kaggle output.
kaggle kernels output merouanefaik/qwen-gguf-q4-eval `
  -p "$env:TEMP\q4_eval_jsonl" `
  --file-pattern "results/quantization/.*\.jsonl$"

$base = Join-Path $env:TEMP "q4_eval_jsonl\results\quantization"
$q3 = Get-ChildItem -Directory "$base\qwen3_gguf" | Select-Object -First 1 -ExpandProperty FullName
$q15 = Get-ChildItem -Directory "$base\qwen15_gguf" | Select-Object -First 1 -ExpandProperty FullName

python slm-engineering\01_benchmark\current\quality\analyze_code_quality.py `
  --run-dir $q3 --run-dir $q15 `
  --labels qwen3_base_q4 qwen15_sft_v3_q4 `
  --tasks code_generation code_refactoring unit_test_generation `
  --output-json slm-engineering\01_benchmark\current\quality\code_quality.json

python -m pip install "ruff==0.17.6"
python slm-engineering\01_benchmark\current\quality\lint_q4_outputs.py `
  --results-root $base `
  --output-json slm-engineering\01_benchmark\current\quality\lint_q4_outputs.json `
  --output-md slm-engineering\01_benchmark\current\quality\lint_q4_outputs.md
```

## Limitations

- The AST profile is standard-library only. The Ruff comparison adds style and
  static checks, but there is still no type checking (`mypy`), branch coverage or
  runtime profiling.
- Complexity is an approximation; nested functions and boolean expressions can
  inflate it.
- Only the first fenced block is analysed. Outputs with several blocks or prose
  are under-represented.
- The Ruff references are not gold standards: the `code_generation` reference is
  reconstructed, the `code_refactoring` reference is the original code (the task
  has identity targets), and the unit-test reference is a hidden test module
  written for execution, not for style.
- No auto-fix is applied. The counts describe the saved outputs, not what a
  formatter would produce.
- No FP16-versus-Q4 comparison: only Q4 outputs were available locally.
- Only three tasks are covered. `bug_detection`, `code_completion` and
  `code_explanation` are not included.
- Raw generated code and reference code are not stored in the reports.

Output format and task failures are reported separately as an error-rate proxy
in [`../errors/`](../errors/). That proxy is not a quality ranking either.
