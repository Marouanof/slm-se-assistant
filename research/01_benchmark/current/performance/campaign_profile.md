# Repeated Ollama campaign — p50/p95, RSS and cost

**Status:** local CPU deployment profile, not a quality benchmark. Single machine, sequential requests, one model at a time.

## Method

- Date: 2026-12-04T13:22:10Z (UTC).
- Models: `slm-qwen15-sft-v3:q4_k_m`, `slm-qwen3-base:q4_k_m`.
- Prompts: `medium`, `short`.
- Repeats: 3; `num_ctx=4096`, `num_thread=2`, `num_predict=64`.
- Streaming `/api/chat`; TTFT is the first non-empty content chunk.
- One request at a time, one model at a time; free-RAM guard and explicit unload.
- Peak RSS is the Ollama server process and its children, sampled every 0.25 s.
- Cost is compute time at a configurable rate of `0.35 USD/hour`; it is not an energy measurement.

## Per model and prompt

| Model | Prompt | n | TTFT p50 | TTFT p95 | Total p50 | Total p95 | tok/s p50 | Out tokens | Prompt eval p50 | Free RAM min | Peak Ollama RSS | Cost / 1k tasks |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `slm-qwen15-sft-v3:q4_k_m` | `medium` | 3 | 2.27 s | 7.38 s | 9.42 s | 13.76 s | 7.42 | 53.00 | 0.15 s | 9.49 GiB | 1.14 GiB | $0.9155 |
| `slm-qwen15-sft-v3:q4_k_m` | `short` | 3 | 2.30 s | 2.73 s | 4.89 s | 5.40 s | 7.63 | 20.00 | 0.16 s | 9.41 GiB | 1.14 GiB | $0.4755 |
| `slm-qwen3-base:q4_k_m` | `medium` | 3 | 2.27 s | 11.36 s | 14.82 s | 23.90 s | 5.10 | 64.00 | 0.20 s | 8.68 GiB | 2.06 GiB | $1.4404 |
| `slm-qwen3-base:q4_k_m` | `short` | 3 | 2.31 s | 3.22 s | 16.68 s | 17.51 s | 4.48 | 64.00 | 0.25 s | 9.07 GiB | 2.06 GiB | $1.6220 |

## Per model

| Model | n | TTFT p50 | TTFT p95 | Total p50 | Total p95 | tok/s p50 | Free RAM min | Peak Ollama RSS | Cost / 1k tasks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `slm-qwen15-sft-v3:q4_k_m` | 6 | 2.28 s | 6.66 s | 7.42 s | 13.04 s | 7.55 | 9.41 GiB | 1.14 GiB | $0.7210 |
| `slm-qwen3-base:q4_k_m` | 6 | 2.29 s | 10.11 s | 15.81 s | 23.08 s | 5.07 | 8.68 GiB | 2.06 GiB | $1.5375 |

## KV-cache proxy

The first run of a model/prompt is cold; the following runs are warm. A cold/warm prompt-eval speedup above 1 suggests prompt-prefix cache reuse. This is a proxy, not a controlled KV-cache benchmark.

| Model | Prompt | Cold prompt eval | Warm prompt eval p50 | Speedup |
|---|---|---:|---:|---:|
| `slm-qwen15-sft-v3:q4_k_m` | `medium` | 2.55 s | 0.14 s | 18.15× |
| `slm-qwen15-sft-v3:q4_k_m` | `short` | 0.70 s | 0.15 s | 4.65× |
| `slm-qwen3-base:q4_k_m` | `medium` | 5.74 s | 0.19 s | 29.63× |
| `slm-qwen3-base:q4_k_m` | `short` | 1.22 s | 0.22 s | 5.51× |

## Limitations

- Single laptop, sequential requests; no batching or concurrent serving.
- Peak RSS is the Ollama server process tree, not the full system commit charge or page-file pressure; memory-mapped weights may be undercounted.
- Cost is compute time at a chosen rate, not energy or cloud billing.
- The prompts are synthetic and short; they are for deployment planning, not for estimating benchmark latency.
- Cold TTFT includes model load; use `prompt_eval_p50_s` for the prompt-processing component.

