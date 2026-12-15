# DevSLM Inference Contract

This document is the boundary between the **app** (frontend + backend) and the
**inference gateway**. The app calls only the `/v1/*` routes below. The gateway
implements them in front of a real **Ollama** server — it is not a mock; it adds
the exact response shapes, the six contract error codes, and token/latency
telemetry that Ollama does not provide directly.

Base URL: `http://inference-gateway:8001` (env `LLM_BASE_URL`). In local dev the
gateway is published on `http://localhost:8002`. The app never calls Ollama or the
gateway from the browser.

There are **no fine-tuning or job routes** here; fine-tuning is done externally
(see [`finetune/`](../finetune/)) and `GET /v1/jobs` returns `404`.

---

## `POST /v1/chat/completions` — OpenAI-compatible, SSE streaming

Request:

```json
{
  "model": "slm-qwen3-base:q4_k_m",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "stream": true,
  "max_tokens": 2048,
  "temperature": 0.2
}
```

The task can be routed explicitly with the `X-DevSLM-Task` header or a `?task=`
query parameter (values: `code_generation`, `bug_detection`, `code_completion`,
`code_refactoring`, `code_explanation`, `unit_test_generation`). Otherwise the
`model` string is resolved by exact tag, alias, or prompt inference, falling back
to `DEFAULT_MODEL`.

Streamed response (one JSON per `data:` line, terminated by `data: [DONE]`):

```
data: {"choices":[{"delta":{"content":"Found "}}]}
data: {"choices":[{"delta":{"content":"1 critical"}}]}
data: {"choices":[{"delta":{"content":" issue..."}}]}
data: {"usage":{"prompt_tokens":842,"completion_tokens":61,"latency_ms":1240,"ttft_ms":240}}
data: [DONE]
```

The `usage` object on the final chunk is mandatory. Every agent call must emit it
— this feeds LLMOps and evaluation.

With `"stream": false` the gateway returns a single non-streaming
`chat.completion` object carrying `choices[].message.content` and `usage`.

## `GET /v1/models`

```json
{
  "models": [
    {"id":"slm-qwen3-base:q4_k_m",    "ready":true, "quant":"Q4_K_M", "ctx":8192},
    {"id":"slm-qwen15-sft-v3:q4_k_m", "ready":true, "quant":"Q4_K_M", "ctx":8192}
  ]
}
```

`ready` reflects whether the tag is present in Ollama. These are the only two tags
the gateway serves.

## `GET /v1/gpu/stats`

The key set is fixed. With no GPU, the gateway reports a truthful CPU/RAM profile
under the same keys (`vramUsed`/`vramTotal` are host RAM in GiB).

```json
{"vramUsed":4.1,"vramTotal":5.6,"utilPct":38,"tempC":0,"powerW":0,"ts":"2026-12-15T10:00:00Z"}
```

## `GET /health`

Gateway liveness plus the current free-RAM figure:

```json
{"status":"ok","service":"inference-gateway","ram_free_gib":1.8}
```

## Error shape (all endpoints)

```json
{"error":{"code":"MODEL_OVERLOADED","message":"free RAM below guard","retryAfterMs":3000}}
```

Codes: `MODEL_OVERLOADED`, `MODEL_NOT_READY`, `CONTEXT_EXCEEDED`, `RATE_LIMITED`,
`SANDBOX_FAILED`, `INTERNAL`.

`?fail=<CODE>` on `/v1/chat/completions` is a test hook the contract test relies
on; the gateway keeps it.
