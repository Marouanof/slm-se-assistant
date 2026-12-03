# Ollama CPU latency profile

**Status:** measurement script and guarded local profile, with the 2026-12-03
run recorded below. This is a deployment profile, not a quality benchmark and
not a pass@k run.

The profile measures what a backend actually waits for on the CPU-only laptop:

- wall-clock time to first streamed content token (TTFT);
- total request wall time;
- Ollama load, prompt-eval and eval durations;
- output tokens and Ollama eval throughput;
- available physical RAM before and after each request.

It does not measure TTFT inside the team application, KV-cache reuse or
batching. Those remain separate gaps.

## Method

- Models: `slm-qwen15-sft-v3:q4_k_m`, `slm-qwen3-base:q4_k_m`.
- Two public synthetic prompts: `short` and `medium`.
- Streaming `/api/chat`, so the first non-empty content chunk defines TTFT.
- `num_ctx=4096`, `num_thread=2`, `num_predict=128`, `temperature=0`,
  `seed=42`, `keep_alive=30s`.
- One request at a time, one model at a time; explicit `ollama stop` after each
  model group.
- Abort if available physical RAM is below 3.0 GiB; request timeout 180 s.
- No raw generated output is stored. The JSON keeps only metrics and a SHA256
  digest of the response.

The local run uses the laptop profile, not the full benchmark routing. Results
are single observations unless `--repeats` is raised.

## Reproduce

```powershell
python research\01_benchmark\current\performance\measure_ollama_latency.py `
  --json-out research\01_benchmark\current\performance\latency_profile.json
```

More samples:

```powershell
python research\01_benchmark\current\performance\measure_ollama_latency.py `
  --repeats 2 --json-out "$env:TEMP\latency_profile.json"
```

## Results

Run on 2026-12-03, one observation per model/prompt, `num_predict=128`:

| Model | Prompt | State | TTFT | Total | Load | Prompt eval | Eval | Out tokens | Ollama tok/s | Done | Free after |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 1.5B SFT v3 | medium | cold | 7.81 s | 13.46 s | 2.63 s | 3.04 s | 5.65 s | 56 | 9.91 | stop | 9.01 GiB |
| 1.5B SFT v3 | short | warm | 2.59 s | 4.67 s | 0.01 s | 0.53 s | 2.08 s | 20 | 9.63 | stop | 9.01 GiB |
| 3B base | medium | cold | 13.99 s | 37.39 s | 6.45 s | 5.51 s | 23.40 s | 128 | 5.47 | length | 8.24 GiB |
| 3B base | short | warm | 2.96 s | 26.50 s | 0.01 s | 0.90 s | 23.53 s | 128 | 5.44 | stop | 8.24 GiB |

“Cold” means the first request after model load (`load_s > 0.01`); “warm” means
the second request with the same model already resident. Available physical RAM
was 10.07 GiB before the run and never fell below 8.24 GiB during it. The 3B
medium response hit the 128-token cap (`done_reason=length`); the 3B short
response stopped at exactly 128 tokens. Output lengths are not matched, so
compare TTFT and tokens/s rather than total time alone.

## Interpretation

- Warm TTFT is **2.59 s** for the 1.5B and **2.96 s** for the 3B. Cold TTFT is
  much higher: **7.81 s** and **13.99 s**, because model load and the first
  prompt evaluation are included.
- Steady-state generation is about **9.6–9.9 tok/s** for the 1.5B and
  **5.4–5.5 tok/s** for the 3B. The 3B is roughly 1.8× slower per generated
  token in this profile.
- A 128-token 3B answer takes about **23.5 s** of eval time. The 1.5B needs only
  about **2.1 s** for the 20-token short answer. This is the practical reason
  the 1.5B remains the default for short tasks.
- The 3B cold start is not suitable for a blocking first interaction. After the
  model is resident, a ~3 s TTFT is usable for asynchronous or queued work, not
  for a snappy chat UI.
- The 3B tends to be verbose: both 3B requests reached 128 tokens, and the
  medium request was truncated. `num_predict` is therefore both a safety cap
  and a quality risk; do not present a `done_reason=length` answer as complete.
- The memory guard stayed well above its 3.0 GiB threshold. The lowest observed
  available physical RAM was **8.24 GiB** after the 3B request.
- This profile does **not** measure KV-cache reuse, batching or energy. It is
  sequential Ollama inference with one model resident at a time, not a serving
  benchmark.

The next useful measurements are repeated warm runs for p50/p95, `num_thread=4`
versus `2`, context 2048/8192, and a separate KV-cache/batching setup. Those
should not be mixed into this table without changing the method.

## Limitations

- TTFT includes the first request's model load when the model is cold; the
  `load_s` column separates that cost.
- The prompts are synthetic and short. They are suitable for deployment
  planning, not for estimating benchmark latency.
- Ollama does not expose KV-cache reuse or batching in this profile. No such
  claim is made.
- Available physical RAM is not peak RSS and does not measure page-file
  pressure.
- This report does not claim execution-based quality, pass@k or energy.
