# Ollama smoke test — 2026-12-03

Initial end-to-end validation of the CPU deployment profile, plus a short
post-Q4-evaluation recheck. These are smoke tests, not the full 670-example
benchmark.

## Environment

- Windows laptop, AMD Ryzen 3 3250U, 2 cores / 4 threads, 18 GB RAM
- No NVIDIA CUDA
- Ollama `0.40.16`
- `num_ctx=8192`, `num_predict=512`, `temperature=0`, `top_p=1.0`,
  `repeat_penalty=1.0`

## Qwen 1.5B SFT v3 Q4_K_M

- Ollama tag: `slm-qwen15-sft-v3:q4_k_m`
- GGUF size: `986 048 192` bytes
- SHA256: `929417c61f01d1f0338a276528a05c90ade1b1cf7ad9889051f7f4e2d30b955f`
- Architecture: Qwen2, 1.5B, Q4_K_M
- Template: project Qwen chat template
- Prompt: `Write a Python function that returns the sum of two integers.`
- `num_predict`: 128 requested; generation stopped at 20 tokens
- Wall time: `10.95 s`
- Eval time: `2.18 s`
- Throughput: `9.19 tok/s`

Response:

```python
def sum_two_integers(a, b):
  return a + b
```

## Qwen 3B base Q4_K_M

- Ollama tag: `slm-qwen3-base:q4_k_m`
- Base: official Ollama `qwen2.5-coder:3b`
- Size: `1.9 GB`
- Architecture: Qwen2, 3.1B, Q4_K_M
- Template: official Ollama Qwen template
- Prompt: `Write a Python function that returns the sum of two integers.`
- `num_predict`: 128 requested; generation stopped at 128 tokens
- Wall time: `33.67 s`
- Eval time: `23.73 s`
- Throughput: `5.39 tok/s`

Response excerpt:

```python
def add_two_numbers(a, b):
    """
    This function takes two integers as input and returns their sum.
    """
    return a + b
```

## Post-Q4-evaluation recheck (2026-12-03)

After downloading and validating the full Q4 evaluation, both Ollama tags were
called again through the local API with the same prompt and `num_predict=16`.
This is a liveness check, not a benchmark.

| Model | Tokens | Eval time | Wall time | Throughput |
|---|---:|---:|---:|---:|
| `slm-qwen15-sft-v3:q4_k_m` | 16 | 1.59 s | 9.88 s | ~10.1 tok/s |
| `slm-qwen3-base:q4_k_m` | 16 | 2.63 s | 14.54 s | ~6.1 tok/s |

Both returned valid Python snippets. The earlier 128-token smoke test remains
the reference for longer responses.

## Interpretation

- Both models load and generate through Ollama on CPU.
- The 1.5B SFT model is fast enough for interactive single-request use.
- The 3B base is slower and should be reserved for code generation, bug
  detection and completion, as planned.
- The measured throughput is in the expected range for this CPU.
- The custom GGUF hash computed locally matches the layer hash used by Ollama.

## What this does not prove

- This smoke test itself does not measure the six benchmark metrics; the full
  670-example Q4_K_M run does, and is reported in
  [`quantized_report.md`](quantized_report.md).
- Q8_0 is not covered by this smoke test. It was evaluated separately in the
  full Q8_0 run; see [`quantized_report.md`](quantized_report.md).
- It does not validate multi-user concurrency.
- The 3B model is the official Ollama build, not a byte-identical conversion of
  the HF checkpoint used in the benchmark.

## Next

The full 670-example Q4_K_M evaluation is complete on Kaggle T4. A prompt/token
audit and a 3-example/task pilot A/B are done; no prompt was adopted. The
remaining CDC work is a larger A/B, pass@k, branch coverage, a full security
audit, code-quality metrics, energy and the 5-minute demo.
