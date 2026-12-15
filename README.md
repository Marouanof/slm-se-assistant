# DevSLM

An AI software engineering platform for small language models (SLM). Every screen
operates on real data: the connected GitHub repository, real Ollama models behind
the inference gateway, real Postgres state, real Docker-sandbox execution, and real
GitHub Actions/deployment APIs. There is no demo/mock inference path.

Fine-tuning is performed externally on Google Colab using Unsloth with
LoRA/QLoRA (PEFT). The deployment host has no local GPU, so the backend does not
train; it imports the exported adapter as an Ollama tag and serves it through the
inference gateway. The reproducible workflow lives in [`finetune/`](finetune/).

## Quickstart

```bash
cp .env.example .env
# set GITHUB_TOKEN (fine-grained PAT) and ADMIN_PASSWORD in .env
docker compose up --build
```

Then open:

| Service | URL |
| --- | --- |
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000/api/health |
| Inference gateway | http://localhost:8002/v1/models |
| Ollama | http://localhost:11434 |

The admin login is seeded from `ADMIN_EMAIL` / `ADMIN_PASSWORD` (there is no
public sign-up). GitHub repositories are imported live with `GITHUB_TOKEN`.

## What each screen does

1. **Dashboard** — real KPIs, recent PRs, agent status, evaluation trend, quality
   snapshot. “Connect GitHub” syncs the authenticated user's live repositories.
2. **Code Analysis** — PR review or single-file review. The real diff/file is sent
   to the model; findings are parsed from strict JSON and persisted. “Apply” posts a
   real GitHub PR review comment.
3. **AI Agents** — chat with a specialist agent. The request carries the active repo
   and the real contents of any file mentioned in the prompt; each run is recorded.
4. **Tests** — generate tests from a real file, run them in the Docker sandbox
   against real repo files, and commit the suite to a real GitHub branch.
5. **Models** — the live model tags from the gateway, real GPU/CPU telemetry, and
   metrics from real evaluation runs. No fine-tuning UI.
6. **Evaluation** — runs a real model + sandbox harness and reports only measured
   metrics (pass@k, hallucination rate, cost/task, energy, memory), plus five
   controlled ablation studies (base-vs-SFT, quantisation, prompt, context,
   single-vs-multi-agent).
7. **DevOps** — live GitHub Actions runs/jobs/logs. Promote/rollback creates a real
   GitHub deployment after approval, or returns an explicit integration error.
8. **Security** — runtime threat feed/safeguards, a real repository scan that
   fetches repo files and persists secret/pattern findings, and a labelled
   red-team harness with measured detection rates.

## Research & automation

Beyond the screens, the backend ships the research and operational surfaces the
course brief calls for:

- **Ablation studies** — `POST /api/evaluation/benchmark/ablations` runs controlled
  arms over the shared benchmark harness and persists each comparison.
- **Full metric set** — pass@k, hallucination rate, cost/task, energy (RAPL or a
  labelled estimate) and per-run memory, alongside the existing correctness metrics.
- **Real MCP** — `mcp/` implements the Model Context Protocol (JSON-RPC 2.0,
  revision `2024-11-05`) over stdio and Streamable HTTP, behind the security
  pipeline (`mcp/protocol.py`, `mcp/server.py`, `mcp/stdio.py`).
- **LLMOps registries** — DB-backed prompt registry (content-hashed immutable
  versions), dataset registry and evaluation index (`llmops/registry.py`,
  `api/ops.py`), plus persisted agent trajectories.
- **Agent autonomy budgets** — per-run step/token/cost/time ceilings that stop a
  run cleanly instead of looping (`agents/budget.py`).
- **CI/CD assistant** — `.github/workflows/devslm.yml` runs the assistant on PRs
  (AI review → test gen + sandbox run → quality/supply-chain scan → PR comment)
  and on pushes (quality + red-team scan).

## Architecture

```
frontend (React 18 + Vite + Tailwind + TanStack Query + Zustand)
        │  REST + SSE
backend  (FastAPI + SQLModel + LangGraph + httpx)
        │                    │
        ▼                    ▼
   postgres          inference-gateway ──► ollama (real SLM tags)
        │
        └──► GitHub REST API (repos, PRs, files, Actions, deployments)
        └──► Docker sandbox (real test execution)
```

The frozen `/v1/*` inference contract lives in [docs/contract.md](docs/contract.md);
the gateway implements it in front of Ollama.

## Layout

```
devslm/
├── docker-compose.yml     # frontend, backend, ollama, inference-gateway, postgres
├── Makefile               # make dev | test | gateway-check | e2e | screenshots
├── docs/contract.md       # the /v1/* contract (frozen)
├── frontend/              # React app, 8 screens
├── backend/               # FastAPI app (api, agents, security, mcp, llmops, db)
└── inference-gateway/     # /v1/* contract + Ollama routing/telemetry
```

## Screenshots

Full-page screenshots of every screen live in
[`docs/screenshots/`](docs/screenshots/). With the app running, regenerate them
with:

```bash
make screenshots
```

| | |
| --- | --- |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Code Analysis](docs/screenshots/code-analysis.png) |
| ![AI Agents](docs/screenshots/agents.png) | ![Tests](docs/screenshots/tests.png) |
| ![Models](docs/screenshots/models.png) | ![Evaluation](docs/screenshots/evaluation.png) |
| ![DevOps](docs/screenshots/devops.png) | ![Security](docs/screenshots/security.png) |

## End-to-end run

`make e2e` runs the Playwright script against a running stack:

```bash
docker compose up -d
make e2e
```

## Configuration

All configuration is via environment variables — see [.env.example](.env.example).
Notable knobs:

- `LLM_BASE_URL` — where the backend finds inference (`http://inference-gateway:8001`).
- `DEFAULT_MODEL` — default real tag (`slm-qwen3-base:q4_k_m`).
- `GITHUB_TOKEN` — a real fine-grained PAT; required for every repository call.
- `GITHUB_WEBHOOK_SECRET` — verifies inbound GitHub webhooks.
- `DEPLOY_{STAGING,CANARY,PRODUCTION}_URL` — health-probe targets for environments.
- `ADMIN_EMAIL` / `ADMIN_PASSWORD` — seeded admin login.

## Local development (no Docker)

```bash
# inference gateway + ollama (or point LLM_BASE_URL at a running gateway)
cd inference-gateway && pip install -r requirements.txt && uvicorn main:app --port 8001

# backend
cd backend && pip install -r requirements.txt && uvicorn main:app --reload --port 8000

# frontend
cd frontend && npm install && npm run dev
```

With `DATABASE_URL` unset the backend falls back to SQLite (`devslm.db`).

## Build phases

The foundation (shell, `/v1/*` contract, API skeleton, design system) is in place
and runs end to end. The production remediation is captured in `fix.md`.
