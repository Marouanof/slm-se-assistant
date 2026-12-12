# DevSLM Inference Contract

This document is the frozen boundary between the **app** (frontend + backend) and the
**mock-llm** inference server. The app must never call anything outside this contract.
When the real model track ships, only the mock is replaced; the app is untouched.

Base URL: `http://mock-llm:8001` (env `LLM_BASE_URL`). In local dev: `http://localhost:8001`.

---

## `POST /v1/chat/completions` — OpenAI-compatible, SSE streaming

Request:

```json
{
  "model": "qwen-7b-lora",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "stream": true,
  "max_tokens": 2048,
  "temperature": 0.2
}
```

Streamed response (one JSON per `data:` line, terminated by `data: [DONE]`):

```
data: {"choices":[{"delta":{"content":"Found "}}]}
data: {"choices":[{"delta":{"content":"1 critical"}}]}
data: {"choices":[{"delta":{"content":" issue..."}}]}
data: {"usage":{"prompt_tokens":842,"completion_tokens":61,"latency_ms":1240,"ttft_ms":240}}
data: [DONE]
```

The `usage` object on the final chunk is mandatory. Every agent call must emit it — this
feeds LLMOps and evaluation.

## `GET /v1/models`

```json
{
  "models": [
    {"id":"qwen-7b-lora", "ready":true, "quant":"int8", "ctx":8192},
    {"id":"phi-3.5-mini", "ready":true, "quant":"fp16", "ctx":4096},
    {"id":"qwen-1.5b",    "ready":false,"quant":"int4", "ctx":8192}
  ]
}
```

## `GET /v1/gpu/stats`

```json
{"vramUsed":18.2,"vramTotal":24,"utilPct":94,"tempC":68,"powerW":310,"ts":"2026-11-28T10:00:00Z"}
```

## `GET /v1/jobs`

```json
{
  "jobs": [
    {"id":"job-001","name":"QLoRA · Qwen-7B","baseModel":"qwen-7b","method":"qlora",
     "status":"completed","progress":100,
     "config":{"r":16,"alpha":32,"lr":2e-4,"epochs":3},
     "createdAt":"...","completedAt":"..."}
  ]
}
```

## `POST /v1/jobs`

Accepts `{name, baseModel, method, config}` and enqueues. Returns the job.

## `GET /v1/jobs/:id/loss` — SSE

```
data: {"step":10,"loss":2.41}
data: {"step":20,"loss":2.12}
...
data: [DONE]
```

## Static file routes (read by app, written by mock)

`GET /api/models/benchmark` → reads `models/benchmark.json`:

```json
{
  "lastRun":"2026-11-28T10:00:00Z",
  "dataset":"swesmith-v1",
  "tasks":["code-gen","completion","bug-detect","explain","refactor","test-gen"],
  "models":[
    {"name":"Qwen2.5-7B","params":"7B","code":92,"tests":88,"bugs":85,
     "latencyMs":1200,"vramGB":8.4,"costPerTask":0.11,"best":true},
    {"name":"Qwen2.5-1.5B","params":"1.5B","code":76,"tests":71,"bugs":70,
     "latencyMs":400,"vramGB":2.1,"costPerTask":0.03,"best":false},
    {"name":"Phi-3.5-mini","params":"3.8B","code":84,"tests":79,"bugs":77,
     "latencyMs":800,"vramGB":4.2,"costPerTask":0.07,"best":false}
  ]
}
```

`GET /api/evaluation/runs` → reads `models/evaluation-runs.json`:

```json
{
  "runs":[
    {
      "id":"run-0042","model":"qwen-7b-lora","dataset":"swesmith-v1",
      "metrics":{
        "passAt10":0.87,"unitTestPassRate":0.94,"coverage":0.87,
        "bugPrecision":0.86,"bugRecall":0.82,"bugF1":0.84,
        "vulnDetection":0.79,"compileSuccess":0.98,"hallucinationRate":0.03,
        "latencyMs":1200,"ttftMs":240,"tokensPerSec":48,
        "inputTokens":1840,"outputTokens":412,"costPerTask":0.11,
        "vramGB":8.4,"energyWh":0.021
      },
      "ablations":{
        "baseVsFineTuned":{"before":0.61,"after":0.87,"deltaPct":42},
        "fp16VsInt8":{"before":1.20,"after":0.80,"deltaPct":-33},
        "standardVsOptimizedPrompt":{"before":1840,"after":1120,"deltaPct":-39},
        "singleVsMultiAgent":{"before":0.72,"after":0.87,"deltaPct":21}
      },
      "createdAt":"2026-11-28T10:00:00Z"
    }
  ]
}
```

## Error shape (all endpoints)

```json
{"error":{"code":"MODEL_OVERLOADED","message":"Queue depth 42","retryAfterMs":3000}}
```

Codes: `MODEL_OVERLOADED`, `MODEL_NOT_READY`, `CONTEXT_EXCEEDED`, `RATE_LIMITED`,
`SANDBOX_FAILED`, `INTERNAL`.
