# DevSLM — Model Integration Plan (Ollama)

> **Status:** proposal. This document is a plan only — no application code is changed.
> It describes how to replace the mocked inference server (`mock-llm`) with the real
> SLM artifacts in `/home/ibrahim/Desktop/models/` served through **Ollama**, while
> keeping the frozen app boundary in [`docs/contract.md`](contract.md) intact.

---

## 0. TL;DR

The app already speaks a frozen, OpenAI-compatible contract (`/v1/*`) and the project
explicitly states *"When the real model track ships, only `mock-llm` is replaced."*
So the integration is:

1. Install **Ollama** on the host, import the two GGUFs as tagged models.
2. Add a thin **`inference-gateway`** service that speaks the same `/v1/*` contract but
   forwards to Ollama, adding: task→model routing, contract error codes, `usage`
   accounting (tokens/latency/TTFT), a CPU-profile resource guard, and the trianing-job
   and static-data routes the app expects.
3. Point `LLM_BASE_URL` at the gateway and refresh `models/benchmark.json` +
   `models/evaluation-runs.json` with the **real measured numbers** already present in
   the handoff package.
4. Keep `mock-llm` as the default so the Playwright demo stays deterministic; switch to
   the gateway with one env var.

**Why a gateway and not Ollama directly?** Because the app needs four things Ollama does
not provide: the exact `/v1/*` shapes, the six contract error codes, `prompt_tokens /
completion_tokens / latency_ms / ttft_ms` telemetry, and four non-LLM routes
(`/v1/jobs`, `/v1/jobs/:id/loss`, `/v1/gpu/stats`, static JSON). Pointing the backend
straight at Ollama would break [`scripts/contract_test.py`](../scripts/contract_test.py).

---

## 1. What you have (verified inventory)

### 1.1 Model artifacts — `/home/ibrahim/Desktop/models/archive/`

| File | Bytes | SHA256 (prefix) | Role |
|---|---:|---|---|
| `qwen15-sft-v3-q4_k_m.gguf` | 986,048,192 (0.92 GiB) | `929417c61f01d1f0…` | Custom Qwen2.5-Coder-**1.5B** SFT v3 `checkpoint-968`, Q4_K_M |
| `qwen2.5-coder-3b-instruct-q4_k_m.gguf` | 2,104,932,800 (1.96 GiB) | `724fb256bec1ff06…` | Official Qwen2.5-Coder-**3B**-Instruct, Q4_K_M |
| `Modelfile.qwen15-sft-v3` | 536 B | — | Ollama tag for the 1.5B |
| `Modelfile.qwen3-base-local` | 548 B | — | Ollama tag for the packaged 3B GGUF (offline) |
| `Modelfile.qwen3-base` | 326 B | — | Ollama tag that pulls `qwen2.5-coder:3b` (online) |
| `model_manifest.json` | 5,922 B | — | Single source of truth: files, checksums, routing, tags |
| `verify_models.py` | 6,988 B | — | File/tag verifier (exit 0 = package ready) |
| `verification.json` | 2,243 B | — | Last verifier output — **`"ready": true`** |

Both GGUF files are present and match their manifest size/SHA256. The package verifier
already reports `ready: true`.

### 1.2 Authoritative task routing (`model_manifest.json`)

| Task | Profile id | Ollama tag |
|---|---|---|
| `code_generation` | `qwen3_base_q4_k_m` | `slm-qwen3-base:q4_k_m` |
| `bug_detection` | `qwen3_base_q4_k_m` | `slm-qwen3-base:q4_k_m` |
| `code_completion` | `qwen3_base_q4_k_m` | `slm-qwen3-base:q4_k_m` |
| `code_refactoring` | `qwen15_sft_v3_q4_k_m` | `slm-qwen15-sft-v3:q4_k_m` |
| `code_explanation` | `qwen15_sft_v3_q4_k_m` | `slm-qwen15-sft-v3:q4_k_m` |
| `unit_test_generation` | `qwen15_sft_v3_q4_k_m` | `slm-qwen15-sft-v3:q4_k_m` |

`phi4_mini_base` is optional (quality-optimal routing only) and is **not** part of the
3-model laptop profile.

### 1.3 Generation parameters (identical in all three Modelfiles)

```
temperature 0 · top_p 1.0 · top_k 1 · repeat_penalty 1.0 · repeat_last_n 64
presence_penalty 0 · frequency_penalty 0 · seed 42
num_ctx 8192 · num_predict 512
stop "<|im_end|>" · stop "<|endoftext|>"
TEMPLATE = ChatML (<|im_start|>role … <|im_end|>)
```

These match the Kaggle eval `gen_config` exactly
(`temperature 0.0, do_sample false, top_p 1.0, top_k 1, max_new_tokens 512,
repetition_penalty 1.0, stop [<|im_end|>, <|endoftext|>], max_input_tokens 8192, seed 42`).
**Reproducing this config is required** for the published benchmark numbers to be valid.

> ⚠️ The app's `llm_client.stream_chat` sends `temperature=0.2` by default and
> `max_tokens=2048`. Ollama request options **override** the Modelfile, so the gateway
> must pin `temperature=0`, `top_k=1`, `seed=42`, `num_predict≤512` unless explicitly
> overridden (see §5.1).

### 1.4 Real measured benchmark results (from the handoff package)

Extracted from `…/archive(1)/slm-benchmark-private/results/quantization/quantization_summary.json`
(runs executed on a **Tesla T4**; local CPU numbers will be slower — see §11).

**Qwen2.5-Coder-3B-Instruct Q4_K_M** — `slm-qwen3-base:q4_k_m`

| Task | n | latency s (mean) | tok/s | in/out tokens | headline metric |
|---|---:|---:|---:|---|---|
| `code_generation` | 242 | 1.574 | 80.7 | 180.6 / 127.2 | **pass@1 = 0.7355**, compile_rate 0.9959 |
| `bug_detection` | 100 | 0.971 | 64.6 | 674.4 / 62.1 | precision 0.50, recall 0.64, **F1 = 0.5614**, acc 0.4949 |
| `code_completion` | 83 | 0.199 | 70.0 | 130.2 / 14.6 | exact_match 0.3012, edit_sim 0.6736 |

**Qwen2.5-Coder-1.5B SFT v3 Q4_K_M** — `slm-qwen15-sft-v3:q4_k_m`

| Task | n | latency s (mean) | tok/s | in/out tokens | headline metric |
|---|---:|---:|---:|---|---|
| `code_refactoring` | 60 | 0.609 | 132.4 | 202.9 / 80.1 | **pass@1 = 0.9833**, compile_rate 1.0, changed 1.0 |
| `code_explanation` | 100 | 0.512 | 125.8 | 273.7 / 65.0 | **rouge_l = 0.2123**, headings_ok 1.0 |
| `unit_test_generation` | 85 | 0.752 | 124.9 | 222.7 / 94.2 | valid_suite 0.5647, **mutation_kill 0.9627**, syntax_ok 0.9882 |

### 1.5 Benchmark datasets — `…/archive(1)/slm-benchmark-private/data/datasets/`

`test/` split (inputs, public) and `private/test/` split (hidden references) for six
tasks — 1,340 rows / 15.5 MB total:

| Task | test rows | private rows |
|---|---:|---:|
| `bug_detection` | 100 | 100 |
| `code_completion` | 83 | 83 |
| `code_explanation` | 100 | 100 |
| `code_generation` | 242 | 242 |
| `code_refactoring` | 60 | 60 |
| `unit_test_generation` | 85 | 85 |

Task names map 1:1 to the app's evaluation `TASKS` in
[`backend/api/evaluation.py`](../backend/api/evaluation.py#L107) (`code-gen, completion,
bug-detect, explain, refactor, test-gen`) and to the routing table in §1.2.

> Note: the archive is flattened with literal `\` in filenames (extracted on Windows).
> Dataset files are named like `data\datasets\test\bug_detection.jsonl`.

### 1.6 Runtime envelope (documented operational limits)

From the package README: **CPU-only, one model at a time, sequential requests,
`num_ctx=8192`, `num_thread=2`, 3.0 GiB free-RAM guard.**

### 1.7 Host reality check

- CPU: **AMD Ryzen 5 5500U**, 6 cores / 12 threads. No GPU (`nvidia-smi` absent).
- RAM: **~5.6 GiB total** (≈1 GiB free / ≈4.3 GiB swap in use under current load).
- **Ollama is not installed** (`command -v ollama` → not found).

The 3B Q4_K_M needs ≈2.6 GiB resident and the 1.5B ≈1.2 GiB. **Only one model may be
resident at a time** — the 3 GiB guard and a single-flight lock are mandatory, not
optional, on this machine.

---

## 2. What the app expects (the frozen contract)

The backend is the *only* caller of `LLM_BASE_URL`
([`backend/agents/llm_client.py`](../backend/agents/llm_client.py)); everything routes
through `stream_chat` / `complete`. Required surface:

| Route | Consumer | Notes |
|---|---|---|
| `POST /v1/chat/completions` | agents chat, `/analyze`, `/tests`, evaluation harness, LangGraph nodes | OpenAI SSE; **final `usage` chunk is mandatory** |
| `GET /v1/models` | `GET /api/models/available` | `{models:[{id,ready,quant,ctx}]}` — **not consumed by the UI today** |
| `GET /v1/gpu/stats` | Models screen (5 s poll) | `{vramUsed,vramTotal,utilPct,tempC,powerW,ts}` |
| `GET /v1/jobs`, `POST /v1/jobs` | Models screen "Fine-tuning" tab | `{jobs:[{id,name,baseModel,method,status,progress,config,createdAt}]}` |
| `GET /v1/jobs/:id/loss` | Models screen loss chart | SSE `{"step","loss"}` → `[DONE]` |
| `GET /api/models/benchmark` | Models screen table | read from disk (`models/benchmark.json`) |
| `GET /api/evaluation/runs` | Evaluation screen | read from disk (`models/evaluation-runs.json`) |

**Error shape (all routes):** `{"error":{"code":…,"message":…,"retryAfterMs":…}}` with
codes `MODEL_OVERLOADED` (503), `MODEL_NOT_READY` (503), `CONTEXT_EXCEEDED` (413),
`RATE_LIMITED` (429), `SANDBOX_FAILED` (502), `INTERNAL` (500).

`?fail=<CODE>` on `/v1/chat/completions` is a **test hook** the contract test relies on;
the gateway must keep it.

Model strings the app sends today: `qwen-7b-lora` (default in
[`agents.py`](../backend/api/agents.py#L33), [`analyze.py`](../backend/api/analyze.py#L34),
[`evaluation.py`](../backend/api/evaluation.py#L124), [`seed.py`](../backend/db/seed.py#L159)).

---

## 3. Gap analysis — Ollama vs. the contract

| Contract need | Ollama provides | Gap → gateway work |
|---|---|---|
| `POST /v1/chat/completions` SSE + `usage` | `/api/chat` (SSE) **or** `/v1/chat/completions` (OpenAI) | Add `latency_ms` + `ttft_ms`; map `prompt_eval_count`/`eval_count` → `prompt_tokens`/`completion_tokens`; identify the routed tag |
| Model name `qwen-7b-lora` | concrete tags only | Alias + task routing table (§5.2) |
| `GET /v1/models` shape | `/api/tags`, `/api/ps` | Reshape; `quant`/`ctx` from the manifest |
| `GET /v1/gpu/stats` | nothing (no GPU) | Synthesize a **CPU/RAM profile** with the same keys |
| `GET /v1/jobs` + loss | nothing (no trainer) | Serve model **build/provenance** jobs; replay a stored log |
| 6 contract error codes | `{"error":"…"}` strings | Map + attach `retryAfterMs` |
| Static `/api/models/benchmark`, `/api/evaluation/runs` | — | Serve the shared `models/*.json` |
| 3 GiB guard, one model at a time | partial (`OLLAMA_MAX_LOADED_MODELS`, `OLLAMA_NUM_PARALLEL`) | Add RAM guard + single-flight lock |

---

## 4. Target architecture

```
frontend ──REST/SSE──► backend (FastAPI) ──/v1/*────► inference-gateway (FastAPI)
                                    │                        │  /api/chat (SSE)
                                    │                        ▼
                                    ├──► postgres       ollama server (llama.cpp, CPU)
                                    └──► models/*.json        └── GGUF weights (bind-mounted)
                                          ▲
                                          └── refreshed from the handoff benchmark results

(unchanged, default)         backend ──/v1/*────► mock-llm
```

Two backends behind one switch:

```
LLM_BASE_URL=http://mock-llm:8001          # default — deterministic demo/e2e
LLM_BASE_URL=http://inference-gateway:8001 # real models
```

Everything below the `LLM_BASE_URL` line is interchangeable; the app never changes.

---

## 5. Component spec — `inference-gateway/`

New service, sibling to `mock-llm/`. FastAPI + httpx + sse-starlette + psutil.

```
inference-gateway/
├── Dockerfile              # python:3.11-slim
├── requirements.txt        # fastapi, uvicorn[standard], httpx, sse-starlette, psutil
├── main.py                 # /v1/* + /api/* routes
├── routing.py              # task→tag, alias→tag, per-profile params
├── ollama_client.py        # async wrapper over /api/chat, /api/tags, /api/ps, /api/show
├── errors.py               # Ollama→contract error mapping
├── guard.py                # RAM guard + single-flight asyncio.Lock
└── fixtures/
    ├── jobs.json           # model build/provenance jobs (see §5.5)
    └── loss-*.jsonl        # optional replayed training logs (see §5.5)
```

### 5.1 `POST /v1/chat/completions`

Flow:

1. **Resolve the model** → Ollama tag (§5.2).
2. **Resolve params** from the profile: `num_ctx=8192`, `num_predict=min(client max_tokens, 512)`,
   `temperature=0`, `top_p=1`, `top_k=1`, `seed=42`, `stop=[<|im_end|>,<|endoftext|>]`.
   Client-supplied `temperature` is **ignored** unless `ALLOW_CLIENT_SAMPLING=1`
   (the evaluated config is greedy — honoring 0.2 would invalidate the benchmark numbers).
3. **Guard** (§5.8): if free RAM < `RAM_GUARD_GIB` (default 3.0) → `MODEL_OVERLOADED`;
   otherwise take the single-flight lock.
4. **Call Ollama** `POST {OLLAMA_BASE_URL}/api/chat` with `stream:true`,
   `keep_alive:"30m"`, `options:{num_ctx, num_predict, num_thread:2, …}`.
5. **Stream out** in the frozen shape, measuring TTFT at the first content chunk:

```
data: {"choices":[{"delta":{"content":"Found "}}]}
data: {"choices":[{"delta":{"content":"1 critical"}}]}
data: {"usage":{"prompt_tokens":842,"completion_tokens":61,"latency_ms":1240,"ttft_ms":240}}
data: [DONE]
```

Usage mapping from Ollama's final `done:true` object:

| Contract field | Source |
|---|---|
| `prompt_tokens` | `prompt_eval_count` |
| `completion_tokens` | `eval_count` |
| `ttft_ms` | `(load_duration + prompt_eval_duration) / 1e6`, else wall-clock to first token |
| `latency_ms` | `total_duration / 1e6`, else wall-clock |

`?fail=<CODE>` short-circuits to the mapped error (for `contract_test.py`).

The default app params today are `temperature=0.2, max_tokens=2048`. The gateway
**caps** `max_tokens` at 512 and pins greedy decoding. If a caller needs other values,
they pass an explicit profile alias (§5.2) or the gateway flag is set.

### 5.2 Model name mapping

The app sends one string (`qwen-7b-lora`). Resolution order:

```
1. exact Ollama tag (slm-qwen3-base:q4_k_m, slm-qwen15-sft-v3:q4_k_m) → use as-is
2. routing alias (§1.2 profile ids/qwen-7b-lora)                      → mapped tag
3. optional explicit task hint  ?task=<task>  |  X-DevSLM-Task: <task> → routed tag
4. fallback                                                           → MODEL_NOT_READY
```

| Incoming `model` | Resolves to |
|---|---|
| `qwen-7b-lora` (app default) | `slm-qwen3-base:q4_k_m` |
| `slm-qwen3-base:q4_k_m` / `qwen3_base_q4_k_m` | `slm-qwen3-base:q4_k_m` |
| `slm-qwen15-sft-v3:q4_k_m` / `qwen15_sft_v3_q4_k_m` | `slm-qwen15-sft-v3:q4_k_m` |

**Optional (recommended) upgrade — true per-task routing.** The app already passes the
`model` string straight through (`RunBody.model`, `ChatBody.model`, `DEFAULT_MODEL`).
Two contract-compatible options:

- **A (no backend change):** the gateway infers the task from the system prompt
  (each agent has a distinct `SYSTEM_PROMPT` in [`backend/agents/`](../backend/agents/)).
- **B (tiny backend change):** send `X-DevSLM-Task` derived from the caller's task.
  Cleanest, but touches the backend — defer to a later phase.

Recommend **A** for v1 (add an env `ROUTE_BY_PROMPT=1`), **B** when the evaluation
harness is wired for per-task model selection.

### 5.3 `GET /v1/models`

Return one entry per manifest profile (keeps the shape even though the UI doesn't read
it):

```json
{"models":[
  {"id":"slm-qwen3-base:q4_k_m",     "ready":true, "quant":"Q4_K_M", "ctx":8192},
  {"id":"slm-qwen15-sft-v3:q4_k_m",  "ready":true, "quant":"Q4_K_M", "ctx":8192}
]}
```

`ready` = present in `GET {OLLAMA_BASE_URL}/api/tags`; `quant`/`ctx` from the manifest.

### 5.4 `GET /v1/gpu/stats` — CPU profile

No GPU exists, but the key set is frozen. Report CPU/RAM telemetry under the same keys:

```json
{"vramUsed":4.1,"vramTotal":5.6,"utilPct":38,"tempC":0,"powerW":0,"ts":"…Z"}
```

| Key | CPU source | Fallback |
|---|---|---|
| `vramUsed` | `psutil.virtual_memory().used` in GiB | — |
| `vramTotal` | `psutil.virtual_memory().total` in GiB | — |
| `utilPct` | `psutil.cpu_percent()` | 0 |
| `tempC` | `/sys/class/thermal/thermal_zone*/temp` | 0 |
| `powerW` | RAPL `intel-rapl`/`amd_energy` if readable | 0 |

`utilPct` becomes "CPU utilisation" and `vram*` "RAM" in the UI — a truthful CPU profile
without changing the contract.

### 5.5 `GET /v1/jobs`, `POST /v1/jobs`, `GET /v1/jobs/:id/loss`

Ollama cannot train, so "fine-tuning" is reframed honestly as **model build /
provenance**. `jobs.json` describes how each shipped artifact was produced:

```json
{"jobs":[
  {"id":"build-qwen15-sft-v3","name":"SFT v3 · Qwen2.5-Coder-1.5B",
   "baseModel":"qwen2.5-coder-1.5b","method":"qlora","status":"completed","progress":100,
   "config":{"checkpoint":968,"ctx":8192,"quantBits":4},
   "createdAt":"…","completedAt":"…"},
  {"id":"build-qwen3-base","name":"Base · Qwen2.5-Coder-3B",
   "baseModel":"qwen2.5-coder-3b","method":"none","status":"completed","progress":100,
   "config":{"ctx":8192,"quantBits":4},
   "createdAt":"…","completedAt":"…"}
]}
```

> The handoff package records **no training hyperparameters** (r/alpha/lr/epochs). The UI's
> `Job.config` is `Record<string, number>`, so we surface only what is verifiable
> (checkpoint, context, quant bits). Do **not** invent r/alpha/lr/epochs. If the real
> hyperparameters are recovered later, drop them in here.

- `POST /v1/jobs` — optional: registers a new **packaging** job (e.g. `ollama create`
  from a customer adapter). Not required for v1; can return `405` or a stub.
- `GET /v1/jobs/:id/loss` — if a training log exists for the job, replay it
  (`fixtures/loss-<id>.jsonl`); otherwise return a minimal deterministic curve so the
  chart still renders. This is a **replay of stored training logs**, not live training.

### 5.6 Static routes

Serve `MODELS_DIR/benchmark.json` and `MODELS_DIR/evaluation-runs.json` verbatim
(same `MODELS_DIR` volume the mock uses). The backend reads them straight from disk, so
this route only exists for `contract_test.py`, which hits the inference port directly.

### 5.7 Error mapping

| Trigger | Contract code | HTTP | `retryAfterMs` |
|---|---|---|---|
| Gateway RAM guard fails | `MODEL_OVERLOADED` | 503 | 3000 |
| Ollama busy / request timeout | `MODEL_OVERLOADED` | 503 | 3000 |
| Ollama 404 / model missing / `status: loading` | `MODEL_NOT_READY` | 503 | — |
| prompt > `num_ctx` (`context length exceeded`) | `CONTEXT_EXCEEDED` | 413 | — |
| Ollama 429 | `RATE_LIMITED` | 429 | 2000 |
| sandbox/exec failure surfaced by a caller | `SANDBOX_FAILED` | 502 | — |
| anything else | `INTERNAL` | 500 | — |

All errors use `{"error":{"code","message","retryAfterMs"}}`.

### 5.8 RAM guard + single-flight lock

```python
if psutil.virtual_memory().available < RAM_GUARD_GIB * 2**30:
    raise LLMError("MODEL_OVERLOADED", "free RAM below guard", 503, retry_after_ms=3000)
async with _single_flight:            # asyncio.Lock — one generation at a time
    async for chunk in ollama_chat(...):
        yield chunk
```

Pair with Ollama server env: `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`,
`OLLAMA_KEEP_ALIVE=30m`. This enforces the documented "one model at a time, sequential"
envelope on a 5.6 GiB host.

### 5.9 Configuration

| Env | Default | Purpose |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://ollama:11434` | Ollama server |
| `INFERENCE_MODE` | `gateway` | `gateway` \| `mock` (informational) |
| `MODELS_DIR` | `/app/models` | shared JSON volume |
| `RAM_GUARD_GIB` | `3.0` | free-RAM floor before dispatch |
| `ROUTE_BY_PROMPT` | `0` | infer task from system prompt |
| `ALLOW_CLIENT_SAMPLING` | `0` | honor client `temperature` |
| `ROUTING_DEFAULT_TAG` | `slm-qwen3-base:q4_k_m` | fallback for bare aliases |
| `REQUEST_TIMEOUT_S` | `300` | CPU generation can be slow |

---

## 6. Populate the real benchmark / evaluation JSON

`models/benchmark.json` and `models/evaluation-runs.json` currently hold **fixture**
numbers. Refresh them from §1.4. The schemas are fixed
([`frontend/src/api/types.ts`](../frontend/src/api/types.ts#L97-L123)).

### 6.1 `benchmark.json` (per-model row)

| Field | Source | 3B | 1.5B |
|---|---|---|---|
| `name` | friendly | `Qwen2.5-Coder-3B` | `Qwen2.5-Coder-1.5B-SFT-v3` |
| `params` | manifest | `3B` | `1.5B` |
| `code` | code_gen/refactor pass@1 ×100 (round) | `74` | `98` |
| `tests` | unit_test valid_suite / completion edit_sim ×100 | `67` (completion edit_sim) | `57` (valid_suite) |
| `bugs` | bug_detection F1 ×100 | `56` | `—` (not run; carry or omit) |
| `latencyMs` | mean latency ×1000 (representative task) | `1574` | `609` |
| `vramGB` | **resident RAM** footprint (≈ GGUF size + overhead) | `≈2.6` | `≈1.2` |
| `costPerTask` | tokens × the app's price model | compute | compute |
| `best` | pick the higher pass@1 profile | `true` | `false` |

`costPerTask` should reuse the harness constants in
[`evaluation.py`](../backend/api/evaluation.py#L110) (`PRICE_IN_PER_1K = 0.0004`,
`PRICE_OUT_PER_1K = 0.0016`) so the Models and Evaluation screens agree.

### 6.2 `evaluation-runs.json` (per-run metrics + ablations)

| Metric | Real source | Notes |
|---|---|---|
| `passAt10` | **pass@1** measured | Kaggle ran pass@1, not pass@10 — either relabel or run pass@10 locally |
| `unitTestPassRate` | `unit_test_generation.valid_suite_rate` (0.5647) | or `mutation_kill_rate_mean` (0.9627) |
| `coverage` | *not measured* | the app's harness computes it in the sandbox — measure locally |
| `bugPrecision/Recall/F1` | `bug_detection` 0.50 / 0.64 / **0.5614** | real |
| `compileSuccess` | `compile_rate` 0.9959 / 1.0 | real |
| `latencyMs` | mean latency ×1000 | GPU-measured; **re-measure on CPU** |
| `ttftMs` | *not measured in Kaggle runs* | measure locally (gateway reports it) |
| `tokensPerSec` | 80.7 / 124.9 | real |
| `inputTokens`/`outputTokens` | means × n | real |
| `costPerTask` | price model | compute |
| `vramGB` | resident RAM | CPU semantics |
| `energyWh` | *not measured* | optional; RAPL estimate or leave carried |

**Ablations** (`baseVsFineTuned`, `fp16VsInt8`, `standardVsOptimizedPrompt`,
`singleVsMultiAgent`): only `baseVsFineTuned` has real supporting data (base vs SFT);
the other three are not measured in this package. Either measure them or keep them
clearly labelled as carried. **Do not fabricate.**

### 6.3 Optional: real evaluation harness against the datasets

The app's `POST /api/evaluation/run` already solves dataset instances, executes the
returned code in the Docker sandbox, and writes a fresh run
([`evaluation.py`](../backend/api/evaluation.py#L207-L235)). Point it at
`…/data/datasets/test/*.jsonl` (matching the 6 task names) to generate **real** run rows
from the live models instead of hand-refreshing the JSON. This is the strongest,
most honest numbers path — recommended once Ollama is wired.

---

## 7. Ollama setup

### 7.1 Install (host, CPU-only)

```bash
curl -fsSL https://ollama.com/install.sh | sh
# CPU-only hosts: OLLAMA_NUM_PARALLEL=1, OLLAMA_MAX_LOADED_MODELS=1
export OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_KEEP_ALIVE=30m
```

### 7.2 Import the two tags

```bash
cd /home/ibrahim/Desktop/models/archive
ollama create slm-qwen3-base:q4_k_m    -f Modelfile.qwen3-base-local   # offline (packaged GGUF)
ollama create slm-qwen15-sft-v3:q4_k_m -f Modelfile.qwen15-sft-v3
ollama list
```

(`Modelfile.qwen3-base` is the online variant that pulls `qwen2.5-coder:3b` instead of
the packaged GGUF; prefer the local one so the SHA256 you verified is the one you serve.)

### 7.3 Verify the package + tags

```bash
cd /home/ibrahim/Desktop/models/archive
python verify_models.py --dir . --ollama-host http://localhost:11434
# expect: RESULT: required artifacts verified   (exit 0)

# sanity-check the ChatML template + params on one prompt
ollama show slm-qwen15-sft-v3:q4_k_m
ollama run slm-qwen3-base:q4_k_m "Write a pytest test for a function add(a,b)."
```

Validate the chat template on one prompt **before** pointing the app at it (the README
warns the Ollama tag and the raw GGUF are not guaranteed byte-identical).

---

## 8. docker-compose & `.env` changes

Add two services (opt-in profile so the default stack stays light):

```yaml
  ollama:
    image: ollama/ollama:latest
    profiles: ["models"]
    volumes:
      - ollama:/root/.ollama
      - /home/ibrahim/Desktop/models/archive:/weights:ro   # GGUFs + Modelfiles
    environment:
      OLLAMA_NUM_PARALLEL: "1"
      OLLAMA_MAX_LOADED_MODELS: "1"
      OLLAMA_KEEP_ALIVE: "30m"
    ports: ["11434:11434"]
    # CPU-only: no deploy.resources.gpu block

  inference-gateway:
    build: ./inference-gateway
    profiles: ["models"]
    environment:
      OLLAMA_BASE_URL: http://ollama:11434
      MODELS_DIR: /app/models
      RAM_GUARD_GIB: "3.0"
    volumes:
      - ./models:/app/models
    ports: ["8002:8001"]
    depends_on: [ollama]

volumes:
  ollama: {}
```

Switch the backend to the real models:

```bash
# .env
LLM_BASE_URL=http://inference-gateway:8001   # real models
# or keep the default:
LLM_BASE_URL=http://mock-llm:8001            # deterministic demo / e2e
```

> ⚠️ The GGUF weights live **outside** the repo
> (`/home/ibrahim/Desktop/models/archive/`). Bind-mount that path read-only, or copy the
> two GGUFs into a gitignored `./models/weights/`. Never commit weights.

---

## 9. App-side changes

**None required.** The gateway is drop-in. Optional, later:

| Change | Why | Risk |
|---|---|---|
| `TASKS` in evaluation → real dataset paths | run the real harness (§6.3) | medium |
| `DEFAULT_MODEL` / seed `model` string → `slm-qwen3-base:q4_k_m` | honest labels in UI | low |
| Send `X-DevSLM-Task` (routing option B) | true per-task routing | low |
| Models screen: label `vramGB` → "RAM" when CPU profile | accuracy | low |

---

## 10. Testing & acceptance

| Gate | Command | Expected |
|---|---|---|
| Contract (gateway) | `LLM_BASE_URL=http://localhost:8002 python scripts/contract_test.py` | `CONTRACT OK` |
| Contract (mock, unchanged) | `make contract-test` | `CONTRACT OK` |
| Backend unit | `cd backend && python -m pytest -q` | all pass |
| Typecheck | `cd frontend && npm run typecheck` | clean |
| Demo e2e (mock) | `make e2e` (mock mode) | 8-step demo passes |
| Smoke (real) | `make mock-check` against the gateway | models/gpu/jobs shapes valid |
| End-to-end generation | curl `/v1/chat/completions` via gateway | SSE deltas + one `usage` frame with non-zero `ttft_ms` |
| RAM guard | force free RAM < 3 GiB | `503 MODEL_OVERLOADED` + `retryAfterMs` |

**The e2e demo must keep running against `mock-llm`** so the suite stays deterministic;
the gateway is validated by `contract_test.py` + manual smoke.

---

## 11. Performance & tuning (CPU-only reality)

- The §1.4 latencies were measured on a **Tesla T4**. On this Ryzen 5 5500U expect
  roughly an order of magnitude slower for generation (single-digit to low-tens tok/s).
- Cap `num_predict` at 512 and set `num_thread=2` (the documented envelope) to keep the
  machine (and swap) stable.
- Keep `keep_alive` long (30m) so the loaded model isn't evicted between demo steps, but
  do **not** allow more than one resident model.
- Set generous client timeouts (`REQUEST_TIMEOUT_S=300`); the backend already uses
  `read=None` on the stream, so slow first tokens are tolerated.
- Consider pre-warming with a tiny request after `docker compose up` for the model
  selected by the first demo step.

---

## 12. Risks & mitigations

| Risk | Mitigation |
|---|---|
| ≤1 GiB free RAM → OOM/swap thrash | 3 GiB guard, single-flight lock, `max_loaded_models=1`, `num_thread=2` |
| Ollama tag ≠ verified GGUF bytes | Use the local Modelfiles; re-run `verify_models.py`; validate template first |
| Greedy vs. client `temperature=0.2` mismatch | Gateway pins `temperature=0` unless `ALLOW_CLIENT_SAMPLING=1` |
| `pass@10`/`coverage`/`ttftMs`/`energyWh` not in the package | Measure locally or label as carried — never invent |
| Demo determinism | Keep `mock-llm` as the default `LLM_BASE_URL` |
| Weights accidentally committed | Mount read-only / gitignore; never add GGUF to git |
| Archive files with `\` in names | Normalize filenames when wiring datasets |

---

## 13. Phased rollout

1. **P0 — Ollama ready.** Install, import both tags, `verify_models.py` exits 0, template smoke test.
2. **P1 — Gateway skeleton.** `/v1/models`, `/v1/gpu/stats`, `/v1/jobs(+loss)`, static routes → `contract_test.py` green against it.
3. **P2 — Chat.** `/v1/chat/completions` with routing, usage, errors, guard → manual generation + `make mock-check`.
4. **P3 — Wire the app.** `LLM_BASE_URL` → gateway; click through all 8 screens; LangGraph workflow; evaluation export.
5. **P4 — Real data.** Refresh `benchmark.json`/`evaluation-runs.json` from §1.4; optionally run the real harness (§6.3).
6. **P5 — Polish.** `X-DevSLM-Task` routing, CPU labels in the Models screen, warm-up on boot.

Each phase is independently verifiable and leaves the default stack untouched.

---

## 14. Out of scope

- **Training / fine-tuning on the host.** Ollama does not train; the adapters already
  exist (`checkpoint-968`). The UI's "fine-tuning" tab becomes model-build provenance.
- **Pass@k / energy measurements** not present in the package (would need new runs).
- **GPU telemetry** (no GPU on this host; CPU profile only).
- **Publishing the weights** (the package README marks them "not published yet").

---

## 15. Appendix

### 15.1 Exact Modelfile params (both tags)

```
temperature 0 · top_p 1.0 · top_k 1 · repeat_penalty 1.0 · repeat_last_n 64
presence_penalty 0 · frequency_penalty 0 · seed 42 · num_ctx 8192 · num_predict 512
stop "<|im_end|>" · stop "<|endoftext|>"
```

### 15.2 Route ↔ consumer quick map

```
/v1/chat/completions   ← agents chat, /analyze, /tests, evaluation harness, LangGraph
/v1/models             ← /api/models/available        (unused by UI)
/v1/gpu/stats          ← /api/models/gpu              (Models screen)
/v1/jobs, /jobs/:id/loss ← /api/models/jobs, /jobs/{id}/loss (Models screen)
/api/models/benchmark  ← Models screen table
/api/evaluation/runs   ← Evaluation screen
```

### 15.3 Source facts used in this plan

- Model files, sizes, SHA256, routing, tags: `…/models/archive/model_manifest.json`, `verification.json`, `README.md`.
- Generation params: the three `Modelfile.*` files; confirmed by Kaggle `gen_config`.
- Measured metrics: `…/archive(1)/slm-benchmark-private/results/quantization/quantization_summary.json` and `results/metadata/run_*.json`.
- Datasets: `…/archive(1)/slm-benchmark-private/data/DATA_MANIFEST.json` (1,340 rows).
- Contract: [`docs/contract.md`](contract.md), [`scripts/contract_test.py`](../scripts/contract_test.py).
- App call sites: [`backend/agents/llm_client.py`](../backend/agents/llm_client.py), [`backend/api/models.py`](../backend/api/models.py), [`backend/api/evaluation.py`](../backend/api/evaluation.py).
