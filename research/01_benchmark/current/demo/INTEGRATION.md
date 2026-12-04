# Reference integration client

**Status:** the reference client and its mock tests are delivered (A3a). The
demo integrated with the team application is still pending (A3b).

[`integration_client.py`](integration_client.py) is the smallest adapter between
the application and the measured laptop profile. It is **not** a web server, a
queue, a benchmark or a sandbox. The application owns concurrency, retries,
persistence and the final UI.

## Quick start

From the repository root, with Ollama running and the two tags installed:

```powershell
python research\01_benchmark\current\demo\integration_client.py `
  --task code_generation `
  --prompt "def add(a: int, b: int) -> int:"
```

The prompt is the **task input**, not a full instruction. The client wraps it in
the canonical task template, so the model sees the same contract as the
benchmark. For a longer input, use `--prompt-file`.

```powershell
python research\01_benchmark\current\demo\integration_client.py `
  --task unit_test_generation `
  --prompt-file "$env:TEMP\function.py" `
  --json-out "$env:TEMP\slm_result.json"
```

## Python API

```python
from integration_client import generate

result = generate(
    "code_refactoring",
    source_code,
    host="http://localhost:11434",
)

if result["filter"]["allowed"]:
    show(result["response"])
else:
    show("[blocked by the output filter]")
```

`generate()` returns a JSON-serializable dict:

| Key | Meaning |
|---|---|
| `task` | The task name. |
| `model` | The routed Ollama tag. |
| `wall_s` | Wall-clock time for the request. |
| `eval_count` | Generated tokens reported by Ollama. |
| `tokens_per_s` | Ollama eval throughput. |
| `done_reason` | `stop` or `length`; `length` means truncation. |
| `response` | The generated text, or a redaction marker. |
| `filter` | `allowed`, flag counts, rules and line numbers; excerpts are redacted. |

If a high-severity rule matches, `response` is exactly
`"[redacted: output filter blocked]"` and `filter.allowed` is `false`. The
client removes the dangerous excerpt from the filter metadata before returning
it.

## Routing

| Task | Model |
|---|---|
| `code_generation` | `slm-qwen3-base:q4_k_m` |
| `bug_detection` | `slm-qwen3-base:q4_k_m` |
| `code_completion` | `slm-qwen3-base:q4_k_m` |
| `code_refactoring` | `slm-qwen15-sft-v3:q4_k_m` |
| `code_explanation` | `slm-qwen15-sft-v3:q4_k_m` |
| `unit_test_generation` | `slm-qwen15-sft-v3:q4_k_m` |

The interactive demo runs only four tasks for time. The client exposes all six.

## Request contract

The client sends the same shape as the demo:

```json
{
  "model": "slm-qwen15-sft-v3:q4_k_m",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "stream": false,
  "keep_alive": "30s",
  "options": {
    "temperature": 0.0,
    "top_p": 1.0,
    "repeat_penalty": 1.0,
    "num_ctx": 8192,
    "num_thread": 2,
    "num_predict": 512,
    "seed": 42
  }
}
```

The demo audit uses `num_ctx=4096`; the client defaults to the deployment value
`8192`. Lower it only if the application must share RAM with other processes.

## Guardrails

- Requests must be **sequential**, one in flight, one model resident at a time.
- The client checks for at least 3.0 GiB of free physical RAM before a request.
  It does **not** unload models; the application must switch models only after
  the previous response and can rely on `keep_alive=30s` for idle unload.
- Use a timeout of at least 180 s for the first request; a cold 3B load took
  about 12.4 s in the repeated campaign, and a 128-token 3B response needs about
  23.5 s of eval time.
- Run the output filter on every response. It is a regex review aid, not a
  sandbox; do not execute generated code without the isolated execution
  harness.
- Do not present `done_reason="length"` as a complete answer.

## What remains for A3b

1. Wire `generate()` (or the same payload) into the team application.
2. Record a run of at most 5 minutes on the target laptop: one task from each
   model, the routing table, the filter redaction and the memory guard.
3. Add the application's queue/fallback policy and a clear "model unavailable"
   state.
4. Test the integrated path on the application's own prompts, not only on the
   toy inputs.

The standalone demo and its runbook remain in [`README.md`](README.md). The
handoff contract is also summarized in [`../../../../HANDOFF.md`](../../../../HANDOFF.md)
§6.
