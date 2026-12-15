# DevSLM Platform Guide

A practical guide to the running DevSLM application: what it is, how to start it,
what each screen does, where its data comes from, and which parts run on real
state vs. an external model track.

---

## 1. What DevSLM is

DevSLM is an AI software engineering platform built around small language models
(SLMs). It demonstrates an end-to-end workflow: inspect repositories and pull
requests, review code with an AI agent, generate and sandbox-run tests, evaluate
models, watch CI pipelines, and approve security-sensitive actions.

The platform is **real-data by design**. Routing, the database, authentication,
LangGraph orchestration, the MCP tool server, SSE streaming, safeguard filters,
approvals, audit logging, LLMOps tracing, health checks, the Docker sandbox and
the GitHub integration are all implemented against real state. Model inference is
served by a local **inference gateway** that proxies to **Ollama** — there is no
mock inference path and no demo mode.

Model **fine-tuning is done externally** (on Google Colab, using Unsloth with
LoRA/QLoRA). The backend does not train models; it only imports and serves the
exported adapter as an Ollama tag. See [`finetune/`](finetune/) for the workflow
and `docs/contract.md` for the inference boundary.

### Screens at a glance

| Sidebar label | Route | One-line purpose |
| --- | --- | --- |
| Dashboard | `/dashboard` | KPIs, recent PRs, agent status, evaluation trend, quality snapshot |
| Code Analysis | `/code` | Repository tree, code/diff viewer, static analysis, streaming AI review |
| AI Agents | `/agents` | Chat with specialist agents over MCP tools |
| Tests | `/tests` | Generate, run in a Docker sandbox, and commit tests |
| Models | `/models` | Live gateway tags, telemetry, and metrics from real evaluation runs |
| Evaluation | `/evaluation` | Run a real model + sandbox harness, inspect and export metrics |
| DevOps | `/devops` | Live GitHub Actions runs/logs, environments, promotions, auto-debug |
| Security | `/security` | Threat feed, safeguard toggles, tool console, approvals, audit log |

`/settings` (reached from the top bar) holds per-user/repo configuration. There
is a `/login` route backed by the seeded admin account.

---

## 2. Services and startup

From the repository root:

```bash
cp .env.example .env        # set GITHUB_TOKEN, ADMIN_PASSWORD, admin email
docker compose up --build   # or: make dev
```

Open <http://localhost:3000>. The admin login is seeded from `ADMIN_EMAIL` /
`ADMIN_PASSWORD`; there is no public sign-up. GitHub repositories are imported
live with `GITHUB_TOKEN`.

| Service | URL | Role |
| --- | --- | --- |
| Frontend | `http://localhost:3000` | React 18 + Vite + Tailwind + TanStack Query + Zustand UI |
| Backend API | `http://localhost:8000/api/health` | FastAPI application (port 8000) |
| Inference gateway | `http://localhost:8002/v1/models` | OpenAI-compatible `/v1/*` contract in front of Ollama (host 8002 → container 8001) |
| Ollama | `http://localhost:11434` | Serves the packaged GGUF tags |
| PostgreSQL | `localhost:5432` | Persistent app data, database `devslm` |

Stop with `docker compose down`; `make clean` also removes the database volume.
`make logs` follows all service logs.

### Startup order

| Service | Build source | Notes |
| --- | --- | --- |
| `postgres` | `postgres:16-alpine` | Health-checked with `pg_isready`; data in the `pgdata` volume |
| `sandbox-image` | `backend/sandbox/` | One-shot build of `devslm-sandbox:latest`, then exits |
| `ollama` | `ollama/ollama:latest` | Loads the packaged GGUF tags from a read-only weights mount |
| `inference-gateway` | `inference-gateway/` | Proxies `/v1/chat/completions` to Ollama; adds routing, telemetry, error codes and a RAM guard |
| `backend` | `backend/` | Waits for postgres, the gateway and the sandbox build; mounts `/var/run/docker.sock` |
| `frontend` | `frontend/` | Vite dev server inside `node:20-alpine` |

---

## 3. Models and task routing

The gateway serves exactly two Ollama tags, both Q4_K_M with a context window of
8192:

| Tag | What it is |
| --- | --- |
| `slm-qwen3-base:q4_k_m` | Base Qwen2.5-Coder-3B-Instruct |
| `slm-qwen15-sft-v3:q4_k_m` | A LoRA/SFT fine-tune of Qwen2.5-Coder-1.5B |

Task→model routing is authoritative in `inference-gateway/routing.py` and
mirrored in `backend/agents/routing.py`:

| Task | Tag |
| --- | --- |
| `code_generation` | `slm-qwen3-base:q4_k_m` |
| `bug_detection` | `slm-qwen3-base:q4_k_m` |
| `code_completion` | `slm-qwen3-base:q4_k_m` |
| `code_refactoring` | `slm-qwen15-sft-v3:q4_k_m` |
| `code_explanation` | `slm-qwen15-sft-v3:q4_k_m` |
| `unit_test_generation` | `slm-qwen15-sft-v3:q4_k_m` |

Agents and workflow nodes map to these tasks:

| Agent | Task |
| --- | --- |
| `code-review` | `bug_detection` |
| `test-gen` | `unit_test_generation` |
| `debug` | `bug_detection` |
| `docs` | `code_explanation` |
| `refactor` | `code_refactoring` |
| `devops` | `code_generation` |

When the backend sends an `X-DevSLM-Task` header (or `?task=`), the gateway
resolves the task to a tag; otherwise it resolves the incoming `model` string
(exact tag, alias, or prompt inference) and falls back to `DEFAULT_MODEL`.

---

## 4. Where data lives

| Data | Stored in | Lifetime |
| --- | --- | --- |
| Users, repos, PRs, findings, runs, threats, approvals, settings, CI runs, environments, evaluation runs, LLM traces | PostgreSQL (SQLite when `DATABASE_URL` is unset) | Persistent (`pgdata`) |
| Live GitHub repos, PRs, files, Actions, deployments | Fetched live from the GitHub REST API with `GITHUB_TOKEN`; synced into DB tables where needed | Live / persistent |
| Generated test suites | Request-scoped cache in the backend | Reset on restart |
| Model weights (GGUF) | Outside the repo, mounted read-only into `ollama` | On host |
| Coverages, benchmark results | PostgreSQL tables written by the real run harness | Persistent |

---

## 5. Configuration

Configuration lives in `.env` (gitignored) and `docker-compose.yml`. Copy
`.env.example` as a starting point.

| Variable | Used by | Meaning |
| --- | --- | --- |
| `LLM_BASE_URL` | backend | Where the backend finds inference (default `http://inference-gateway:8001`) |
| `DEFAULT_MODEL` | backend, gateway | Default tag when a request omits a model (`slm-qwen3-base:q4_k_m`) |
| `RAM_GUARD_GIB` | gateway | Free-RAM floor; below it the gateway returns `MODEL_OVERLOADED` |
| `ROUTING_MAX_PREDICT` | gateway | Hard cap on generated tokens per request |
| `OLLAMA_BASE_URL` | gateway | Ollama server (`http://ollama:11434`) |
| `MODELS_ARCHIVE` | compose | Path to the GGUF/Modelfile archive, mounted read-only into `ollama` |
| `DATABASE_URL` | backend | PostgreSQL in compose; falls back to SQLite `devslm.db` locally |
| `JWT_SECRET`, `JWT_EXPIRE_MINUTES` | backend | JWT signing and lifetime |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | backend | Seeded admin login |
| `GITHUB_TOKEN` | backend | Fine-grained PAT used for every repository/PR/Actions/deployment call |
| `GITHUB_WEBHOOK_SECRET` | backend | Verifies inbound GitHub webhooks |
| `DEPLOY_STAGING/CANARY/PRODUCTION_URL` | backend | Health-probe targets for environments (empty → reported as unknown) |
| `SANDBOX_IMAGE` | backend | Image used for isolated test execution |
| `VITE_API_BASE_URL` | frontend | Backend base URL (default `http://localhost:8000`) |
| `AGENTS_POLL_MS`, `GPU_POLL_MS`, `THREATS_POLL_MS`, `PIPELINE_POLL_MS` | frontend | Polling intervals in milliseconds |

**Never commit real tokens.** Keep them in `.env`; rotate any token pasted into
chat, a ticket, or a tracked file.

---

## 6. Developer reference

### Commands

| Command | What it does |
| --- | --- |
| `make dev` / `make up` | `docker compose up --build` |
| `make build` | Build images without starting |
| `make down` / `make clean` | Stop the stack; `clean` also removes the volume and orphans |
| `make logs` | Follow the last 100 log lines from all services |
| `make models-setup` | Import and verify the packaged SLM tags into Ollama |
| `make gateway-check` | Smoke-test the real gateway (models, gpu stats, contract, backend health) |
| `make test` | Backend pytest plus frontend `tsc --noEmit` |
| `make lint` | Ruff on backend; typecheck on frontend |
| `make contract-test` | Assert the frozen `/v1/*` contract against the gateway |
| `make e2e` | Run the Playwright suite against the running stack |
| `make screenshots` | Regenerate the screenshots in `docs/screenshots/` |

### Where the code lives

| Area | Location |
| --- | --- |
| Screens, router, shared components | `frontend/src/screens/`, `App.tsx`, `components/`, `store/useAppStore.ts` |
| API client, hooks, types | `frontend/src/api/client.ts`, `queries.ts`, `types.ts` |
| Backend routes | `backend/api/`, `backend/mcp/`, `backend/integrations/` |
| AI orchestration | `backend/agents/` (`llm_client.py`, `graph.py`, `routing.py`) |
| Security pipeline and sandbox | `backend/security/`, `backend/sandbox/` |
| Data and seed | `backend/db/models.py`, `backend/db/seed.py` |
| Inference gateway + contract | `inference-gateway/`, `docs/contract.md` |
| Fine-tuning (external) | `finetune/` |

---

## 7. Off-app fine-tuning

Training runs on **Google Colab**, not in this stack (the deployment host has no
local GPU). The workflow is:

1. Prepare a small software-engineering instruction dataset (JSONL).
2. Load a Qwen base instruct model with Unsloth in 4-bit and attach a LoRA
   (`r=16`, `lora_alpha=16`).
3. Train with `SFTTrainer` and save the adapter.
4. Export to GGUF (`q4_k_m`) or merge into a full model.
5. Import the GGUF as an Ollama tag and register it in the gateway's routing
   table and `backend/agents/routing.py`.

The reproducible package lives in [`finetune/`](finetune/), including
`finetune/DevSLM_QLoRA_Colab.ipynb`.

---

## 8. What is real, and known limits

**Real:** database persistence, JWT/bcrypt auth, safeguard filtering, human
approvals, append-only audit log, LangGraph orchestration, MCP allowlists, SSE
transport, LLMOps tracing, health checks, HTTP environment probes, HMAC webhook
verification, Docker sandbox execution (no network, read-only filesystem), the
real inference gateway over Ollama, and live GitHub reads/writes.

**External / off-app:**

- Model fine-tuning happens on Colab; the app only imports and serves the result.
- The GGUF weights live outside the repository and are mounted read-only.

**Display-only, by design:**

- The frontend runs the Vite dev server, not a production build.
- Evaluation reports only metrics it actually measures; semantically labelled or
  hardware metrics that need extra data are omitted rather than fabricated.
