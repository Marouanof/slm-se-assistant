# Realism Audit

A record of how the DevSLM app meets its "real data everywhere" rule against the
current architecture.

> This audit describes the **real-data design**. The earlier audit that validated
> a `mock-llm` inference server and a bundled demo dataset is obsolete: the mock
> server, the deterministic mock gateway, the demo Playwright spec and the seeded
> sample repositories have all been removed. There is no mock mode.

---

## Summary

DevSLM runs end to end on real state:

- The **inference gateway** (`inference-gateway/`) speaks the frozen `/v1/*`
  contract and forwards generation to a real **Ollama** server. It is the only
  component that talks to model weights, and it serves exactly two tags
  (`slm-qwen3-base:q4_k_m`, `slm-qwen15-sft-v3:q4_k_m`).
- Every other subsystem is implemented against real state: Postgres persistence,
  JWT/bcrypt auth, the safeguard middleware, the Docker sandbox, the approval
  chain, the append-only audit log, LLMOps tracing, SSE transport, LangGraph
  orchestration, MCP allowlists, and the GitHub REST integration.

The one thing that is deliberately **not** part of this app is model
**fine-tuning**: it is performed externally on Google Colab (Unsloth + QLoRA).
The app only imports and serves the exported adapter. See [`finetune/`](../finetune/).

---

## The inference boundary

| Boundary item | How it works | Notes |
| --- | --- | --- |
| `POST /v1/chat/completions` | Gateway streams deltas + one `usage` frame from Ollama; maps token/latency/TTFT from Ollama's `done` object. | Real generation; no canned text. |
| `GET /v1/models` | Gateway reports `ready` from Ollama's tag list; `quant`/`ctx` from the routing table. | Serves the two known tags only. |
| `GET /v1/gpu/stats` | CPU/RAM profile under the frozen GPU keys. | Honest to the CPU-only host. |
| `GET /v1/jobs` | Not implemented → `404`. | Fine-tuning is off-app. |
| Error codes | `MODEL_OVERLOADED`, `MODEL_NOT_READY`, `CONTEXT_EXCEEDED`, `RATE_LIMITED`, `SANDBOX_FAILED`, `INTERNAL`. | `?fail=<CODE>` is a test hook. |

`scripts/contract_test.py` asserts this boundary against the running gateway,
including that `GET /v1/jobs` returns `404`. `make contract-test` runs it.

---

## What is verified real

- **Auth & session** — `POST /api/auth/login` returns a JWT for the seeded admin;
  wrong credentials return `401`; `GET /api/auth/me` enforces the token; passwords
  are stored as bcrypt hashes.
- **Database** — users, repos, PRs, findings, runs, threats, approvals, settings,
  CI runs, environments, evaluation runs and LLM traces are SQLModel rows that
  survive a backend restart.
- **Security middleware** — input validation, output redaction, tool allowlist,
  human-in-the-loop and sandbox execution each change backend behavior live;
  flags are read per request, not cached at startup.
- **Sandbox** — test execution and patch SHA computation run in a real container
  (`docker run --network=none --read-only --tmpfs /tmp -m 512m`).
- **Approval chain** — a promote creates a pending approval; approving it updates
  the environment version and writes audit rows.
- **LLMOps** — every chat call persists an `LLMTrace` with tokens, latency, TTFT
  and cost.
- **SSE** — analyze, agent chat, CI logs and the threat feed stream real frames
  and close on disconnect.
- **GitHub** — repositories, PRs, files, Actions and deployments come from the
  GitHub REST API with `GITHUB_TOKEN`; there is no fixture fallback.

---

## External / off-app by design

| Item | Where it lives | Why |
| --- | --- | --- |
| Fine-tuning (LoRA/QLoRA) | Google Colab, Unsloth | The host has no local GPU; the backend imports and serves the result only. |
| Model weights (GGUF) | Outside the repo, mounted read-only into `ollama` | Weights are never committed. |
| Semantic / hardware evaluation metrics | Not measured by the app | These need labelled datasets or GPU telemetry; the harness omits them rather than fabricating. |

---

## Known limits

- The frontend runs the Vite dev server, not a production build.
- The GPU/telemetry endpoint reports a CPU/RAM profile, since the deployment host
  has no GPU.
- The gateway enforces a single resident model and a RAM guard on a low-memory
  host, so generation is serialized.
