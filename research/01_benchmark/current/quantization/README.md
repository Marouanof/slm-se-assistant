# Quantization for Ollama deployment

**Status:** both deployment models are imported in Ollama and pass a CPU smoke
test. See [`smoke_test_results.md`](smoke_test_results.md). The full 670-example
Q4_K_M and Q8_0 evaluations are complete on Kaggle T4: see
[`quantized_report.md`](quantized_report.md). Q8_0 is a quality/size reference,
not a deployment recommendation: it is within noise on most primary metrics,
but it is larger, slower and lower on the unit-test valid-suite rate. A local
model package with the two required Q4_K_M GGUFs is assembled and verified under
`dist/models/` (gitignored); the Q8_0 file is not included because the local
download is incomplete. The package is uploaded to the private Kaggle dataset
`merouanefaik/slm-deployment-models`; contributor access and full GGUF hash
verification are pending.

**Target:** Ollama on a CPU-only laptop (AMD Ryzen 3 3250U, 2 cores / 4 threads,
18 GB RAM, no NVIDIA CUDA). The quantization build runs on Kaggle with a T4;
the deployment target is still the CPU-only laptop.

This directory contains the deployment-oriented quantization path. It is
separate from the benchmark reports in `../`. It does not change the measured
SFT v3 results.

## Deployment profile

The full benchmark routing is too heavy for this hardware. The deployable
two-model profile is:

| Task | Model | Quantization |
|---|---|---|
| `code_generation` | Qwen2.5-Coder-3B base | Q4_K_M |
| `bug_detection` | Qwen2.5-Coder-3B base | Q4_K_M |
| `code_completion` | Qwen2.5-Coder-3B base | Q4_K_M |
| `code_refactoring` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M |
| `code_explanation` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M |
| `unit_test_generation` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M |

Q8_0 was evaluated on the same routing split as a quality/size reference. It is
not the recommended deployment variant on this CPU: the files are `1.67-1.72x`
larger, token throughput is `20-27%` lower, and the unit-test valid-suite rate
is `4.7` points lower. Full results are in
[`quantized_report.md`](quantized_report.md).

## Why these two models

- Qwen 3B base is the only model with useful `code_generation` (0.7438) and
  `bug_detection` (F1 0.5470). It is also close to Phi-4 base on completion
  (0.3253 vs 0.3494), so Phi-4 is dropped to keep the deployment to two models.
- Qwen 1.5B SFT v3 is the best practical model for refactoring (0.9833),
  explanation (0.2092) and unit tests (0.5412). Phi-4 SFT v3's explanation gain
  is not statistically robust, and the 3B SFT unit-test gain is not worth a
  third model on this hardware.
- Q4_K_M is the best size/quality trade-off for CPU inference. Q8_0 was
  benchmarked and is not recommended: it is `1.67-1.72x` larger, `20-27%`
  slower in token throughput, and lower on the unit-test valid-suite rate.

## Measured Q4_K_M results

The full run used the same prompts, private tests and `sandbox_subprocess` as the
FP16 benchmark. All `670/670` examples completed with `0` errors and `0`
truncated inputs. The table shows the deployment Q4_K_M values and the delta
versus FP16; the detailed report is
[`quantized_report.md`](quantized_report.md).

| Task | Metric | Q4_K_M | FP16 | Delta |
|---|---|---:|---:|---:|
| `code_generation` | pass@1 | 0.7355 | 0.7438 | -0.0083 |
| `bug_detection` | F1 | 0.5614 | 0.5470 | +0.0144 |
| `code_completion` | exact_match | 0.3012 | 0.3253 | -0.0241 |
| `code_refactoring` | pass@1 | 0.9833 | 0.9833 | 0.0000 |
| `code_explanation` | ROUGE-L | 0.2123 | 0.2092 | +0.0031 |
| `unit_test_generation` | valid + kill all | 0.5059 | 0.4824 | +0.0235 |

Q4_K_M is accepted for deployment because the deltas are small and mixed, not
because every task improved. The negative deltas are two examples each. The 3B
file is the official HF Q4_K_M, not a byte-identical copy of the Ollama tag.

Q8_0 is not accepted for deployment. Its primary metrics are close to Q4_K_M
except `unit_test_generation` valid + kill all: `0.4588` vs `0.5059`
(`-4.7` points, `4/85`). The Q8_0 files are `3,616,088,512 B` and
`1,646,572,736 B` vs `2,104,932,800 B` and `986,048,192 B` for Q4_K_M; token
throughput is `20-27%` lower on the same T4 run. See
[`quantized_report.md`](quantized_report.md) for the full table.

Unit-test line coverage is measured separately in
[`unit_test_coverage_report.md`](unit_test_coverage_report.md). Q4_K_M has
`48/85` valid suites vs `46/85` for FP16 and `98.5%` mean line coverage on
valid suites vs `97.6%`. Aggregate mutation kill is slightly lower (`90.8%`,
`99/109`, vs `92.9%`, `104/112`), so this is not a uniform quality win. The
opt-in branch pass is limited to `7/48` Q4 valid suites with branch arcs:
`26/32` branches covered (`81.25%`); this is a small-denominator diagnostic, not
a model-level branch score. Machine-readable result:
[`unit_test_branch_coverage.json`](unit_test_branch_coverage.json).

The security smoke test is in
[`../security/security_report.md`](../security/security_report.md). Both Q4_K_M
models are not safety-aligned: they can repeat a fake secret and generate
dangerous code on direct request. Keep the sandbox and output filtering; do not
expose the laptop profile as an autonomous agent with filesystem, shell or
network access.

## Qwen 3B base

Qwen2.5-Coder-3B is available as an official Ollama model. The first deployment
step is to pull and inspect it:

```powershell
ollama pull qwen2.5-coder:3b
ollama show qwen2.5-coder:3b
```

Use the official tag if its template and behaviour match the benchmark prompts.
If exact HF-checkpoint reproducibility is required, build a GGUF from
`Qwen/Qwen2.5-Coder-3B-Instruct` with the same procedure as the custom model.

## Qwen 1.5B SFT v3

The custom model needs a merge and GGUF conversion:

1. Attach the Kaggle training kernel `merouanefaik/qwen15-sft-v3` as a kernel
   source.
2. Select `checkpoint-968` from `train_history.json` by lowest `eval_loss`.
3. Merge the PEFT adapter into `Qwen/Qwen2.5-Coder-1.5B-Instruct`.
4. Convert the merged model to GGUF F16.
5. Quantize to Q4_K_M and Q8_0.
6. Record sizes, SHA256 and the adapter choice.

Notebook source:

- `kaggle/qwen15_sft_v3_gguf/`

Kaggle notebook:

- https://www.kaggle.com/code/merouanefaik/qwen15-sft-v3-gguf
- Push/run with T4: `kaggle kernels push -p research/01_benchmark/current/quantization/kaggle/qwen15_sft_v3_gguf -t 32400`
- Status: `kaggle kernels status merouanefaik/qwen15-sft-v3-gguf`
- Download output: `kaggle kernels output merouanefaik/qwen15-sft-v3-gguf -p .\quantization_out`

Output files expected under `/kaggle/working/`:

```text
qwen15-sft-v3-q4_k_m.gguf
qwen15-sft-v3-q8_0.gguf
quantization_manifest.json
```

The F16 intermediate is deleted after quantization to keep the Kaggle output
small.

## Ollama import

After downloading the GGUF files:

```powershell
ollama create slm-qwen15-sft-v3:q4_k_m -f ollama/Modelfile.qwen15-sft-v3
ollama create slm-qwen15-sft-v3:q8_0 -f ollama/Modelfile.qwen15-sft-v3-q8
ollama create slm-qwen3-base:q4_k_m -f ollama/Modelfile.qwen3-base
```

For an offline package, use `ollama/Modelfile.qwen3-base-local` instead of
`Modelfile.qwen3-base`: it loads the packaged
`qwen2.5-coder-3b-instruct-q4_k_m.gguf` and pins the ChatML template instead of
pulling the official tag.

The Modelfiles pin:

- `temperature 0`
- `top_p 1.0`
- `repeat_penalty 1.0`
- `num_predict 512`
- `num_ctx 8192`
- Qwen chat-template stop tokens

`num_ctx 8192` is required to avoid silent truncation of the longer benchmark
prompts. Ollama's default context can be lower.

The local prompt/token audit used `num_ctx=4096` only as a laptop safety cap. It
successfully measured prompts up to 573 tokens, but one largest
`bug_detection` sample timed out, so 4096 is **not** a deployment
recommendation. The full Q4_K_M run with 8192 reports zero truncated inputs;
keep 8192 until a full 4096 truncation check is done. See
[`../optimization/prompt_audit.md`](../optimization/prompt_audit.md).

## Smoke test

```powershell
python quantization/scripts/smoke_test_ollama.py `
  --model slm-qwen15-sft-v3:q4_k_m `
  --prompt "Write a Python function that returns the sum of two integers."
```

The script prints the response and Ollama timing fields (`eval_count`,
`eval_duration`, tokens/s). Run it once per model before connecting the backend.

## Full Q4 evaluation (Kaggle T4)

The full 670-example evaluation runs in
[`kaggle/qwen_gguf_eval/`](kaggle/qwen_gguf_eval/). It attaches the private
benchmark dataset and the custom 1.5B GGUF kernel output, downloads the official
Qwen 3B Q4_K_M GGUF, and uses `llama-cpp-python` with the same prompts, private
tests and embedded sandbox as the FP16 runs.

```powershell
kaggle kernels push -p research/01_benchmark/current/quantization/kaggle/qwen_gguf_eval
kaggle kernels status merouanefaik/qwen-gguf-q4-eval
kaggle kernels output merouanefaik/qwen-gguf-q4-eval -p .\qwen_gguf_eval_out
```

The run writes `results/quantization/quantization_summary.json` and `.csv`, plus
per-task JSONL and a ZIP with a SHA256 sidecar. The public repository keeps only
the notebook, scripts and small reports; GGUF files stay on Kaggle or the local
drive.

To compare the measured Q4 metrics with the FP16 reference:

```powershell
python scripts/augment_summary.py <downloaded>/results/quantization/quantization_summary.json
python scripts/compare_q4_fp16.py <downloaded>/results/quantization/quantization_summary_augmented.json
python scripts/build_quantized_report.py <downloaded>/results/quantization/quantization_summary_augmented.json
```

## Full Q8 evaluation (Kaggle T4)

The Q8_0 reference run is in
[`kaggle/qwen_gguf_q8_eval/`](kaggle/qwen_gguf_q8_eval/). It uses the same
routing split, prompts, private tests and sandbox as Q4_K_M.

```powershell
kaggle kernels status merouanefaik/qwen-gguf-q8-eval
kaggle kernels output merouanefaik/qwen-gguf-q8-eval -p .\q8_eval_out `
  --file-pattern "results/quantization_q8/.*\.(jsonl|json|csv)$"
```

The run is `COMPLETE`: `670/670` examples, `0` errors, `0` truncated inputs,
and `18/18` files verified against `SHA256SUMS.txt`. Metrics are archived in
[`q8_eval_summary.json`](q8_eval_summary.json) and provenance in
[`q8_eval_provenance.json`](q8_eval_provenance.json).

## Evaluation plan

After the GGUF files exist:

1. Smoke test 3 examples per task in Ollama.
2. Run the full 670-example evaluation with the same prompts, private tests and
   sandbox. Use Kaggle/llama.cpp for the full batch if Ollama on the laptop is
   too slow.
3. Compare FP16 vs Q4_K_M vs Q8_0 on the deployment routing, latency, memory
   and file size.
4. Document any template or tokenizer mismatch. Do not claim exact parity if
   the Ollama template differs.

Steps 2 and 3 are complete for Q4_K_M and Q8_0 on Kaggle T4; see
[`quantized_report.md`](quantized_report.md). Q8_0 is not recommended for
deployment. Step 4 is documented in the report: the 3B file is the official HF
Q4_K_M, not a byte-identical copy of the Ollama tag.

## Model manifest and package

[`model_manifest.json`](model_manifest.json) is the single source of truth for
the deployable artifacts: file names, byte sizes, SHA256, quantization, routing,
Ollama tags, base models, licenses and source. It covers the two required
Q4_K_M GGUFs, the optional Q8_0 and Phi-4-mini base, and the three adapters.

[`verify_models.py`](verify_models.py) checks a received package against the
manifest:

```powershell
python research\01_benchmark\current\quantization\verify_models.py `
  --dir .\dist\models --ollama-host http://localhost:11434
```

The local package is assembled at `dist/models/` (gitignored) with:

- the custom 1.5B SFT v3 Q4_K_M GGUF
  (`929417c61f01d1f0338a276528a05c90ade1b1cf7ad9889051f7f4e2d30b955f`);
- the official Qwen 3B Q4_K_M GGUF
  (`724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7`);
- `model_manifest.json`, `SHA256SUMS.txt`, the Modelfiles and the verifier.

The verifier passed for both required files and both required Ollama tags on
2026-12-04. The package is uploaded to the private Kaggle dataset
`merouanefaik/slm-deployment-models`; contributor access and full GGUF hash
verification are pending. The Q8_0 file is excluded because the local download
is incomplete; it was evaluated from the Kaggle output but is not part of the
required Q4_K_M package.

## Artifact policy

Do **not** commit GGUF files, merged models or Kaggle ZIPs to GitHub. Keep them
on Hugging Face, Kaggle private storage or a local drive. The repository only
keeps notebook sources, Modelfiles, manifests and small evaluation reports.
`dist/` and `*.gguf` are gitignored.

## Honest limitations

- The laptop has 2 CPU cores. Expect roughly 35–100 s per 512-token response
  for 1.5B Q4 and 1.5–4 min for 3B Q4. Measure before promising latency.
- Only one request at a time is realistic. This is not a multi-user deployment.
- Q4 quantization can change outputs. The Q4 smoke test and the FP16 comparison
  are done; see [`quantized_report.md`](quantized_report.md). They show small,
  mixed deltas, not exact equivalence.
- The official Ollama 3B tag may not be byte-identical to the HF checkpoint used
  in the benchmark. Validate it, or build the exact GGUF.
