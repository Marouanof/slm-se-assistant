# Ruff comparison of Q4 outputs and references

**Status:** descriptive static comparison. This is not a correctness score, not a pass@k run and not an execution run.

## Method

- Ruff `ruff 0.17.6`, selection `E,F,W,I`, `--isolated --no-cache`, JSON output.
- Extract the first fenced Python block from each saved Q4 output with the execution evaluator's helper; strip the trailing marker and `### Changes` section. Append one trailing newline before linting so `W292` is not an extraction artifact.
- Reference code: private expected function for complete `code_generation` rows, otherwise public signature/docstring + private expected body; private `original_code` for `code_refactoring`; private hidden reference test module for `unit_test_generation`.
- For `unit_test_generation`, `F821` is excluded on both sides because the harness supplies the function under test from the canonical solution; the test module is not expected to define it.
- Count all `E`, `F`, `W` and `I` findings; `E,F,W` is also reported separately because import sorting (`I`) is not a correctness signal.
- Syntax errors are reported separately and excluded from the violation totals and paired deltas. Empty outputs are also separate.
- Generated and reference code are never executed.

## Per-task comparison

| Task | Pairs | Generated syntax errors | Generated violations | Reference violations | Mean delta (gen-ref) | Gen fewer | Equal | Gen more |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `code_generation` | 242 | 1 | 353 | 484 | -0.544 | 85 | 102 | 54 |
| `code_refactoring` | 60 | 0 | 117 | 117 | 0 | 0 | 60 | 0 |
| `unit_test_generation` | 85 | 1 | 56 | 341 | -3.393 | 83 | 0 | 1 |
| **All** | **387** | **2** | **526** | **942** | **-1.081** | **168** | **162** | **55** |

## Rule breakdown (`E,F,W` only)

| Rule | Generated | Reference |
|---|---:|---:|
| `E501` | 109 | 272 |
| `E701` | 0 | 96 |
| `E703` | 1 | 7 |
| `E711` | 2 | 0 |
| `E712` | 30 | 0 |
| `E721` | 1 | 6 |
| `E731` | 0 | 1 |
| `E741` | 14 | 22 |
| `F401` | 10 | 91 |
| `F403` | 4 | 0 |
| `F821` | 1 | 0 |
| `W191` | 60 | 102 |
| `W291` | 86 | 196 |
| `W293` | 169 | 49 |
| `W605` | 1 | 1 |

## Reading

- Across 387 pairs (385 lintable on both sides), generated outputs have 526 Ruff findings and references have 942; the mean paired delta is -1.081 findings per file.
- `code_generation`: 242 pairs, 353 generated vs 484 reference findings; mean delta -0.544. Generated fewer/equal/more: 85/102/54.
- `code_refactoring`: 60 pairs, 117 generated vs 117 reference findings; mean delta +0.000. Generated fewer/equal/more: 0/60/0.
- `unit_test_generation`: 85 pairs, 56 generated vs 341 reference findings; mean delta -3.393. Generated fewer/equal/more: 83/0/1.
- The refactoring result is the clearest signal: 60/60 pairs have identical Ruff counts, consistent with the identity/no-op outputs. Linting cannot distinguish a refactor that did not change the code.
- The unit-test comparison is dominated by reference module size and imports: generated tests are much shorter, not necessarily stronger. Use the valid-suite and mutation results, not this table alone.
- A lower count is not automatically better: a no-op refactor can have few findings because it changed little, and a reference test module can have more findings because it is larger. Read this with the execution metrics, not instead of them.
- `I001` (import sorting) is included in the all-rules totals but excluded from the `E,F,W` table; it is a style signal only.

## Limitations

- Ruff checks style and static errors; it does not check behaviour, test strength, security or API compatibility.
- The `code_generation` reference is the private expected function when it is complete, otherwise the public signature/docstring plus the private expected body; it is not a human-reviewed solution.
- The `code_refactoring` reference is the original code, not a human-written improved version; the task itself has identity/no-op targets.
- No auto-fix is applied. The counts describe the saved outputs, not what a formatter would produce.
- Raw generated code and reference code are not stored in this report.

