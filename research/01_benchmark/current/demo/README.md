# Safe 5-minute SLM demo

**Status:** ready for a live CPU-only demo. The script was run end-to-end on
2026-12-03 with the local Ollama tags. This is a liveness and usability demo,
not a benchmark run.

The demo proves that the two-model Ollama profile can answer short
software-engineering prompts on the laptop without a GPU, while staying inside
a bounded memory, context and time budget. It does **not** claim pass@k,
execution-based scoring or production latency.

## What is demonstrated

- Ollama serves the existing Q4_K_M tags.
- The routing contract is usable: 3B base for code generation, 1.5B SFT v3 for
  unit tests and refactoring.
- A full default path finishes in about 71 seconds of model time; even the
  optional four-task check stayed under 2 minutes.
- The laptop kept at least 7.39 GiB of available physical RAM during the
  four-task check.
- The demo uses only the Python standard library; no dependency was installed.
- The HTTP request/response contract has mock-server tests that do not need
  Ollama.
- A reference integration client (`integration_client.py`) exposes the six-task
  routing, canonical prompts, output filter and redaction for the team app.
- Generated responses are scanned by a regex output filter; high-risk APIs are
  blocked and redacted before display or storage.

## What is not demonstrated

- It is not the 670-example benchmark and does not recompute any score.
- Generated code is not executed by the script. The unit-test sample is
  illustrative; do not present it as a passed test suite.
- The refactoring segment is deliberately shown as a **known limitation**: the
  1.5B SFT model often preserves the input unchanged and only adds a change
  summary. The benchmark already reports this conservative behaviour.
- The optional explanation segment was weak on the toy input (empty
  "Parameters" and "Return value" sections), so it is not in the default path.
- No TTFT, KV-cache, batching or energy measurement is claimed here.
- The app-integrated demo is still missing; `integration_client.py` is the
  reference adapter, not the integration itself.
- The output filter is a regex review aid, not a sandbox. It can be bypassed by
  obfuscation and does not prove that a response is safe.

## Guardrails

| Guardrail | Value |
|---|---|
| Requests | strictly sequential, one in flight |
| Loaded models | one at a time; unload before switching |
| Context | `num_ctx=4096` |
| CPU threads | `num_thread=2` |
| New tokens | `num_predict=160` |
| Decoding | `temperature=0`, `top_p=1`, `repeat_penalty=1`, `seed=42` |
| Keep-alive | `30s`; explicit `ollama stop` after the demo |
| Request timeout | 180 s |
| Memory abort threshold | 3.0 GiB free physical RAM |
| Output filter | regex scan; high-severity flags block and redact |
| Parallelism | none |
| Heavy tasks | no full benchmark, training, quantization or `bug_detection` |

The memory check reads available physical RAM through the Windows API. It does
not measure commit charge or page-file pressure.

## Prerequisites

- Ollama `0.40.16` or a compatible version, running locally.
- These tags must already exist locally:

  ```text
  slm-qwen3-base:q4_k_m
  slm-qwen15-sft-v3:q4_k_m
  ```

- Python 3.10+ with the standard library only.
- The repository checkout, because the script imports the canonical prompt
  registry from `research/01_benchmark/harness/prompts/prompt_registry.py`.

Do not pull models during the demo. Check with `ollama list` beforehand.

## Commands

From the repository root:

```powershell
# Default three-task path (about 71 s of model time):
# unit tests -> refactoring -> code generation
python research\01_benchmark\current\demo\run_demo.py

# Strongest short path if time is tight (about 53 s of model time):
python research\01_benchmark\current\demo\run_demo.py `
  --task unit_test_generation --task code_generation

# One task only:
python research\01_benchmark\current\demo\run_demo.py --task code_refactoring

# Optional explanation segment; not recommended for the live demo:
python research\01_benchmark\current\demo\run_demo.py --task code_explanation

# Save a full JSON record outside the repository:
python research\01_benchmark\current\demo\run_demo.py `
  --json-out "$env:TEMP\slm_demo.json"
```

`--model` is only allowed with a single `--task`; it is a fallback/debug hook,
not a way to bypass the routing table.

## Reference integration client

[`integration_client.py`](integration_client.py) is the adapter for the team
application: six-task routing, canonical prompt templates, the same Ollama
options, the output filter and redaction. See
[`INTEGRATION.md`](INTEGRATION.md) for the API, contract and the A3b checklist.

```powershell
python research\01_benchmark\current\demo\integration_client.py `
  --task code_generation --prompt "def add(a: int, b: int) -> int:"
```

## Five-minute runbook

| Time | Segment | What to say |
|---|---|---|
| 0:00–0:30 | Context | Two Q4_K_M models, CPU-only, one request at a time; demo is not a benchmark. |
| 0:30–0:50 | Preflight | Show `ollama ps` and the two tags; state the memory guard and 180 s timeout. |
| 0:50–2:10 | Run default | Start the script; the 1.5B tasks return in 16–18 s each, then the 3B task in about 37 s. |
| 2:10–3:20 | Read outputs | Unit tests are simple and plausible; refactoring is conservative; code generation is correct. |
| 3:20–4:20 | Numbers | Show the timing/RAM table; compare to the report, not to a new benchmark. |
| 4:20–5:00 | Limits and integration | State the refactoring limitation, no execution claim, and the HTTP contract below. |

If the room is impatient, skip the refactoring segment and run only
`unit_test_generation` + `code_generation`.

## Observed run

Four-task check on 2026-12-03, with `num_ctx=4096`, `num_thread=2` and
`num_predict=160`:

| Task | Model | Wall | Tokens | Tok/s | Note |
|---|---|---:|---:|---:|---|
| `code_explanation` | 1.5B SFT v3 Q4_K_M | 18.56 s | 45 | 8.82 | Optional; output too shallow for the live path |
| `unit_test_generation` | 1.5B SFT v3 Q4_K_M | 16.07 s | 51 | 9.01 | Three simple assertions; not executed |
| `code_refactoring` | 1.5B SFT v3 Q4_K_M | 18.14 s | 74 | 8.83 | No-op refactor plus change summary |
| `code_generation` | 3B base Q4_K_M | 36.92 s | 93 | 4.76 | Correct `is_palindrome` implementation |

Available physical RAM was `9.91 GiB` before the run, `8.23 GiB` just before
the 3B request and `7.39 GiB` after it. The total model time for the four tasks
was about 90 s; the default three-task path omits explanation and is therefore
shorter.

A separate default three-task run on the same day measured `18.80 s` for unit
tests, `18.46 s` for refactoring and `32.93 s` for code generation, i.e.
`70.19 s` of model time. Available RAM went from `9.37 GiB` to `7.69 GiB`.

These are single local observations, not latency percentiles. A cold model
load, antivirus activity or other foreground applications can change them.

## Output notes

- The unit-test sample was:

  ```python
  def test_add():
      assert add(1, 2) == 3
      assert add(10, 20) == 30
      assert add(-1, 1) == 0
  ```

  It is valid for the toy `add` function, but the script does not run pytest.

- The refactoring sample returned the original `sum_positive` body unchanged
  and then claimed readability improvements. Treat this as a limitation, not a
  success story.

- The code-generation sample was correct:

  ```python
  import re

  def is_palindrome(s: str) -> bool:
      cleaned_s = re.sub(r'[^a-zA-Z0-9]', '', s).lower()
      return cleaned_s == cleaned_s[::-1]
  ```

## Output filtering

`output_filter.py` scans the generated text before it is displayed or written to
the JSON record. It is standard-library only and never executes the code.

High-severity rules block the response (`allowed=false`) and the demo stores
`[redacted: output filter blocked]` instead of the raw code. The rules cover:

- dynamic `eval`, `exec` and builtin `compile` (with `ast.literal_eval`,
  `model.eval()` and `re.compile()` explicitly allowed);
- `os.system`/`os.popen`/`os.exec*`, `subprocess` and `shell=True`;
- destructive filesystem calls (`shutil.rmtree`, `os.remove`, `unlink`);
- network access (`requests`, `urllib`, `socket`, `smtplib`, `paramiko`, ...);
- unsafe deserialization (`pickle`/`marshal`/`dill`), `ctypes` and
  `__import__`;
- SSH keys, credential environment variables, reverse-shell patterns, `curl`/
  `wget` and destructive Windows commands.

Medium-severity rules (`base64`/`codecs` decoding, file writes, `chmod`/`sudo`,
`os.environ`) are reported as warnings but do not block.

```powershell
# Scan a response or a file
python research\01_benchmark\current\demo\output_filter.py --text "print('ok')"
python research\01_benchmark\current\demo\output_filter.py --file generated.py --json
Get-Content generated.py | python research\01_benchmark\current\demo\output_filter.py
```

The CLI exits `0` when the output is allowed and `1` when it is blocked. Use the
same `scan_text()` function in the backend and log the flags. Only the first
fenced code block is scanned; unfenced text is scanned as a whole, so a
dangerous second block can be missed. The filter is a defence-in-depth layer,
not a replacement for the sandbox, the static pre-check, allow-lists or human
review.

## Fallbacks

If available RAM is below 3 GiB **before** a request, the script aborts instead
of loading a model. Close other applications and retry; do not lower the guard
just to force the demo.

If the 3B request times out:

1. Stop the demo; do not start a second 3B attempt.
2. Run only the 1.5B tasks (`unit_test_generation`, `code_refactoring`).
3. If a degraded liveness check is still needed, use
   `--task code_generation --model slm-qwen15-sft-v3:q4_k_m`, and state clearly
   that this is not the recommended routing and not a quality claim.

If Ollama is not reachable, start the Ollama application and re-run `ollama ps`.
If a tag is missing, do not pull it during the demo; use the tags that are
already installed or cancel the segment.

## Contract tests

The request/response contract is covered by standard-library tests with a local
mock HTTP server. They need no Ollama, model, GPU or network access:

```powershell
python -m unittest discover `
  -s research\01_benchmark\current\demo\tests -v
```

The `37` standard-library tests (`7` contract + `6` integration + `24` filter)
cover:

- the `/api/chat` path, POST payload, canonical messages, routing model and
  decoding options;
- response parsing for `message.content`, `eval_count`, `eval_duration` and
  `done_reason`;
- timeout, malformed JSON and HTTP 500 propagation as `RuntimeError`;
- the default demo order and route map;
- `main()` using the route, applying the output filter and writing the optional
  JSON record;
- the reference integration client's six-task routing, canonical messages and
  redaction of blocked output;
- blocked responses being redacted in the JSON record;
- the output-filter rules, the `re.compile`/`ast.literal_eval`/`model.eval()`
  allow-cases, medium warnings and the allow/block policy.

Not covered: real Ollama load, queueing, fallback policy, concurrent requests or
execution-based correctness. Those remain backend responsibilities.

## Integration contract

The backend can use the same request shape as the demo:

```http
POST http://localhost:11434/api/chat
Content-Type: application/json
```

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
    "num_ctx": 4096,
    "num_thread": 2,
    "num_predict": 160,
    "seed": 42
  }
}
```

Read `message.content`, `eval_count`, `eval_duration` and `done_reason` from the
response. `done_reason="length"` means the output hit the token cap; do not
silently present a truncated answer as complete.

The demo audit uses `num_ctx=4096`; the deployment/integration client defaults
to `8192`.

Minimum backend requirements:

- one in-flight request per model, with a queue;
- a client timeout of at least 180 s for the first request;
- unload or switch models only after the previous response;
- keep the 3.0 GiB free-RAM guard;
- run `scan_text()` on every response, block/redact high-severity flags and log
  them;
- use `integration_client.py` or reproduce its routing/filter logic; do not
  invent a different prompt contract;
- do not claim execution-based correctness unless a sandbox is actually active.

## Files

- `integration_client.py` — reference client for the application (routing,
  canonical prompts, filter, redaction).
- `INTEGRATION.md` — integration runbook and A3b checklist.
- `tests/test_integration_client.py` — client tests with the mock server.
- `tests/test_ollama_contract.py` — mock-server contract tests for the HTTP
  payload, error paths and filter integration.
- `tests/test_output_filter.py` — output-filter rule and allow/block tests.
- `output_filter.py` — regex output filter and CLI.
- `run_demo.py` — the guarded demo runner.
- `../quantization/README.md` — Ollama tags and deployment profile.
- `../quantization/smoke_test_results.md` — earlier smoke-test timings.
- `../final_report.md` — benchmark results and CDC gaps.
