# DevSLM — Project Instructions

You are working on **DevSLM**, a real-data AI software engineering platform for
small language models (SLMs). This file is the working brief for the repository.

---

## Architecture (current)

```
frontend (React 18 + Vite + Tailwind + TanStack Query + Zustand)   :3000
        │  REST + SSE
backend  (FastAPI + SQLModel + LangGraph + httpx)                  :8000
        │                    │
        ▼                    ▼
   postgres          inference-gateway (:8001; published on :8002) ──► ollama :11434
        │
        └──► GitHub REST API (repos, PRs, files, Actions, deployments)
        └──► Docker sandbox (real test execution)
```

- The **inference gateway** (`inference-gateway/`) speaks the frozen `/v1/*`
  contract and forwards generation to **Ollama**. It serves exactly two tags:
  `slm-qwen3-base:q4_k_m` (base Qwen2.5-Coder-3B) and
  `slm-qwen15-sft-v3:q4_k_m` (a LoRA/SFT Qwen2.5-Coder-1.5B), both Q4_K_M, context
  8192.
- **Task→model routing** is authoritative in `inference-gateway/routing.py` and
  mirrored in `backend/agents/routing.py`. Keep the two tables in sync.
- The `/v1/*` contract is documented in [`docs/contract.md`](docs/contract.md) and
  asserted by `scripts/contract_test.py` (`make contract-test`).

Everything runs on real state. There is **no mock inference path, no demo mode,
and no seeded sample repositories**. The old `mock-llm` design has been removed —
do not reintroduce it or reference it.

---

## The one rule

The only thing outside the app is the **model track**:

- **Fine-tuning is external.** Training runs on Google Colab with Unsloth and
  LoRA/QLoRA, because the deployment host has no GPU. The backend never trains;
  it imports and serves the exported adapter. The reproducible package is
  [`finetune/`](finetune/).
- **Model weights** live outside the repository and are mounted read-only into
  Ollama. Never commit weights.
- The gateway serves whatever Ollama tags the routing table names. Adding a new
  fine-tuned model means exporting it, importing it as an Ollama tag, and
  registering that tag in both routing tables.

Everything else — auth, database, safeguard middleware, the sandbox, GitHub
integration, SSE, LangGraph, the MCP allowlist, the audit log, approvals, error
handling, LLMOps tracing and health checks — must be real. If you find a hardcoded
value, a literal array, a fake `sleep`, or a stub outside the model track, treat
it as a bug.

---

## Ground rules

- **Never add a mock inference server** or connect the app to a model that isn't
  the gateway.
- **Never change the `/v1/*` request/response shapes** — that contract is frozen.
- **Do not add Phi** or any model not present in the routing table.
- **Do not add features outside the brief**; fix what is specified rather than
  expanding scope.
- **Never commit secrets** — tokens, passwords and webhook secrets stay in `.env`
  (gitignored). Rotate anything that leaks into a tracked file.
- Keep `make contract-test` and `make e2e` green.

---

## Common commands

| Command | What it does |
| --- | --- |
| `make up` / `make dev` | Bring the full stack up |
| `make down` / `make clean` | Stop the stack (`clean` removes the DB volume) |
| `make models-setup` | Import + verify the packaged SLM tags into Ollama |
| `make gateway-check` | Smoke-test the real gateway and backend health |
| `make test` | Backend pytest + frontend typecheck |
| `make lint` | Ruff (backend) + tsc (frontend) |
| `make contract-test` | Assert the frozen `/v1/*` contract |
| `make e2e` | Playwright suite against the running stack |
| `make screenshots` | Regenerate `docs/screenshots/` |

---

## Related docs

- [`README.md`](README.md) — project overview and quickstart.
- [`guide.md`](guide.md) — platform guide (services, screens, configuration).
- [`docs/contract.md`](docs/contract.md) — the frozen inference contract.
- [`docs/realism-audit.md`](docs/realism-audit.md) — what is real vs. off-app.
- [`finetune/README.md`](finetune/README.md) — the external Colab fine-tuning workflow.
