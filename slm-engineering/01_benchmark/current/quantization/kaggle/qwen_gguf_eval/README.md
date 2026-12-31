# Qwen GGUF Q4_K_M deployment evaluation

Kaggle T4 notebook that evaluates the **quantized deployment profile** on the
same six-task benchmark, private tests and isolated execution sandbox as the
FP16 runs.

**Status:** version 3 completed on 2026-12-03: `670/670` examples, `0` errors,
`0` truncated inputs. Results:
[`../../quantized_report.md`](../../quantized_report.md).

## Routing

| Task | Model | Quantization |
|---|---|---|
| `code_generation` | Qwen2.5-Coder-3B-Instruct | Q4_K_M |
| `bug_detection` | Qwen2.5-Coder-3B-Instruct | Q4_K_M |
| `code_completion` | Qwen2.5-Coder-3B-Instruct | Q4_K_M |
| `code_refactoring` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q4_K_M |
| `code_explanation` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q4_K_M |
| `unit_test_generation` | Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968` | Q4_K_M |

## Inputs

- Private dataset `merouanefaik/slm-benchmark-baseline`
- Kernel source `merouanefaik/qwen15-sft-v3-gguf` (custom 1.5B Q4_K_M)
- Internet enabled, to download the official
  `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` Q4_K_M file

## Run

```powershell
kaggle kernels push -p slm-engineering/01_benchmark/current/quantization/kaggle/qwen_gguf_eval
kaggle kernels status merouanefaik/qwen-gguf-q4-eval
kaggle kernels output merouanefaik/qwen-gguf-q4-eval -p .\qwen_gguf_eval_out
```

## Output

- `results/quantization/quantization_summary.json` and `.csv`
- Per-task JSONL with prompts, outputs, eval details and timings
- `results/metadata/run_<run_id>.json` with GGUF SHA256, size, GPU and dataset
  hashes
- A ZIP under `/kaggle/working/` with a SHA256 sidecar

The notebook never commits GGUF files. The public repository only keeps the
notebook source, metadata and small reports.

## Notes

- `llama-cpp-python` is installed from the CUDA wheel index matching
  `torch.version.cuda` (currently `cu130` on Kaggle T4).
- Generation settings match the deployment Modelfiles: temperature 0, top_p 1.0,
  top_k 1, repeat penalty 1.0, 512 new tokens, 8192 context.
- The 3B file is the official Qwen GGUF Q4_K_M, the closest reproducible
  equivalent of the Ollama tag. The 1.5B file is the project's custom SFT v3
  Q4_K_M GGUF.
