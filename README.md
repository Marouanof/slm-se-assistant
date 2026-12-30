# DevSLM — SLM-Powered Software Engineering Assistant

DevSLM is a self-hosted, full-stack platform that puts **small language models (SLMs)** to work across the software-engineering lifecycle. It pairs an interactive engineering workspace (code analysis, code completion, multi-agent workflows, test generation, CI debugging, deployment assistance and security scanning) with a ModelOps area (benchmarking, monitoring and operational health).

Everything runs on a local inference stack — **no external LLM API is required**. Models are served by Ollama behind an OpenAI-compatible gateway, so the platform is reproducible, private and CPU-friendly.

> **Branch:** `dev` — application development. The platform runs end-to-end against the real backend, the real inference gateway and real integrations; mock data and placeholder actions are intentionally avoided.

---

## Table of contents

- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Repository layout](#repository-layout)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Testing & quality](#testing--quality)
- [CI/CD integration](#cicd-integration)
- [Security & safety](#security--safety)
- [Team & responsibilities](#team--responsibilities)

---

## Overview

The platform is organised around an **Active Repository** context: every screen, metric and action is scoped to the repository selected by the user. A local-session JWT (established during first-launch onboarding) protects the whole API; the only unauthenticated entry point is the GitHub CI webhook, which is verified by its HMAC signature.

Two model profiles are served together:

- **Qwen2.5-Coder-3B base (Q4_K_M)** — code generation, bug detection and completion;
- **Qwen2.5-Coder-1.5B SFT v3 (Q4_K_M)** — refactoring, explanation and unit-test generation.

Routing, guards and a hard token cap live in the inference gateway, keeping the backend and frontend decoupled from the model runtime.

---

## Features

### Workspace

- **Dashboard** — repository-scoped KPIs (runs, latency, quality overview) and a live system-status panel composed from real backend metrics.
- **Code Analysis** — real static analysis (Semgrep-py) plus AI review, exposing AI-suggested fixes as diffs for both **file** and **PR** modes.
- **AI Agents** — specialist agents (code review, debugging, documentation, test generation, DevOps, CI debugging) and a **LangGraph multi-agent workflow** that streams node-by-node execution (`plan → analyze → code → test → review → deploy → monitor`).
- **Code Completion** — inline completion served through the SLM inference gateway.
- **Tests** — test generation and sandboxed execution with coverage reporting.
- **DevOps** — CI status, **automated debugging of failed runs** (root-cause analysis + proposed diff), GitHub workflow re-run support and environment health monitoring.
- **Security** — repository scanning (`PythonStaticAdapter`, `SecretPatternAdapter`, `SupplyChainAdapter`), runtime safeguards, live threat monitoring (SSE), a human-approval workflow and an audit log.

### ModelOps

- **Benchmarking** — SLM software-engineering benchmark results, model comparisons and routing recommendations.
- **Monitoring** — TTFT, token breakdown and optimisation statistics.
- **Settings** — user configuration and session management.

---

## Architecture

```
+---------------------------+        HTTP/JSON + SSE        +--------------------------------+
|  Frontend                 |  <------------------------->  |  Backend API (FastAPI)         |
|  React + TypeScript (Vite)|                               |  REST + SSE, JWT-protected      |
|  http://localhost:3000    |                               |  http://localhost:8000          |
+---------------------------+                               +---------------+----------------+
                                                                            |
                              /v1 contract (OpenAI-compatible)              |  Postgres (state)
                                                                            v
                                                +-------------------+   +-----------------+
                                                |  Inference        |   |  PostgreSQL 16  |
                                                |  Gateway :8001    |   |  :5432          |
                                                |  routing + guards |   +-----------------+
                                                +---------+---------+
                                                          v
                                                +-------------------+
                                                |  Ollama :11434    |
                                                |  GGUF SLM tags    |
                                                +-------------------+

  Backend additionally drives an isolated  ->  Sandbox container (docker run --network=none)
  Backend also exposes an MCP server        ->  Model Context Protocol (JSON-RPC 2.0)
```

**Request flow.** The browser talks only to the backend. The backend calls the inference gateway over the frozen `/v1/*` contract; the gateway applies routing, RAM/token guards and forwards to Ollama. Test execution is delegated to a short-lived, network-isolated sandbox container that the backend starts through the mounted Docker socket (docker-outside-of-docker).

---

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript 5, Vite 5, React Router, TanStack Query, Zustand, Tailwind CSS, Monaco Editor, Recharts |
| Backend | Python 3.11, FastAPI, Uvicorn, SQLModel, Pydantic v2, PyJWT, SSE-Starlette, LangGraph, LangChain Core |
| Inference gateway | FastAPI, httpx, psutil — OpenAI-compatible `/v1` routing + guards |
| Models | Ollama serving Qwen2.5-Coder GGUF (Q4_K_M) tags |
| Data | PostgreSQL 16 |
| Static analysis | Semgrep, Ruff, Python AST |
| Sandbox | Dedicated Docker image (`--network=none`) |
| Tooling / protocol | Model Context Protocol (JSON-RPC 2.0, rev `2024-11-05`), GitHub App/API, HMAC webhooks |
| Testing | pytest, pytest-asyncio, Playwright |
| Packaging | Docker, Docker Compose, Makefile |

---

## Repository layout

```
.
├── backend/                 FastAPI application
│   ├── api/                 Route modules (auth, repos, analyze, completion, agents, tests,
│   │                        quality, models, evaluation, ci, deploy, security, mcp, ops, settings)
│   ├── agents/              LangGraph workflow + LLM client + specialist agents
│   ├── security/            Input/output filters, sandbox, flags, approval, audit, red-team
│   ├── mcp/                 Model Context Protocol server (protocol, stdio, tools)
│   ├── llmops/              Adapter registry + tracing
│   ├── integrations/        GitHub app, secrets, CI webhook
│   ├── db/                  SQLModel models, session, idempotent seed
│   ├── sandbox/             Sandbox image (Dockerfile + entrypoint)
│   └── tests/               pytest suite
├── frontend/                React + TypeScript SPA
│   ├── src/screens/         Dashboard, CodeAnalysis, Agents, Tests, Benchmark, DevOps,
│   │                        Security, Settings, Onboarding, Unlock
│   ├── src/components/      Design system (Shell, PageHeader, Tabs, Stat, Card, …)
│   ├── src/api/             API client, queries, types
│   └── e2e/                 Playwright end-to-end specs
├── inference-gateway/       OpenAI-compatible gateway in front of Ollama
├── docker-compose.yml       postgres · ollama · inference-gateway · backend · frontend · sandbox
├── Makefile                 Developer tasks
├── .env.example             Environment template
└── .github/workflows/       CI/CD integration
```

---

## Getting started

### Prerequisites

- Docker and Docker Compose
- Node.js 20+ and Python 3.11+ (only for local, non-container development)
- The SLM **GGUF weight archive** (kept outside Git and mounted read-only into Ollama)

### Run the full stack

```bash
cp .env.example .env
docker compose up --build      # or: make dev
```

Once the stack is up:

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API (OpenAPI docs) | http://localhost:8000/docs |
| Inference gateway | http://localhost:8002 |

On first launch you complete an onboarding flow that sets a **local password or PIN** (the platform unlock PIN is provisioned per deployment). All subsequent API calls use the resulting local session.

### Local development (without containers)

```bash
# Backend
cd backend && pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Inference gateway (expects Ollama reachable at OLLAMA_BASE_URL)
cd inference-gateway && pip install -r requirements.txt
uvicorn main:app --reload --port 8001

# Frontend
cd frontend && npm install && npm run dev
```

### Model weights

The GGUF archive and Modelfiles are **never committed**. The `ollama` service mounts them read-only from `MODELS_ARCHIVE` (default `../models/archive`) and serves the tagged models. Import/verify the packaged tags with:

```bash
make models-setup      # imports + verifies the SLM tags into Ollama
make gateway-check     # smoke-tests the /v1 contract and backend health
```

---

## Configuration

All configuration is environment-driven (see [.env.example](.env.example) for the full list). Key variables:

| Variable | Purpose |
|---|---|
| `LLM_BASE_URL` | Backend → inference gateway base URL |
| `DEFAULT_MODEL` | Default served tag (e.g. `slm-qwen3-base:q4_k_m`) |
| `DATABASE_URL` | PostgreSQL connection string |
| `JWT_SECRET`, `JWT_EXPIRE_MINUTES` | Local session signing |
| `MODELS_ARCHIVE` | Path to the read-only GGUF weight archive |
| `RAM_GUARD_GIB`, `ROUTING_MAX_PREDICT` | Gateway resource guards |
| `GITHUB_TOKEN`, `GITHUB_WEBHOOK_SECRET` | GitHub integration (a real PAT is required) |
| `DEPLOY_STAGING_URL` / `DEPLOY_CANARY_URL` / `DEPLOY_PRODUCTION_URL` | Deployment health targets |
| `VITE_API_BASE_URL`, `VITE_LLM_BASE_URL` | Frontend API endpoints |

---

## Testing & quality

```bash
make test            # backend pytest + frontend typecheck
make lint            # ruff (backend) + tsc --noEmit (frontend)
make e2e             # Playwright end-to-end (stack must be running)
make screenshots     # regenerate README screenshots
```

- **Backend:** `cd backend && python -m pytest -q`
- **Frontend typecheck:** `cd frontend && npm run typecheck`
- **End-to-end:** `cd frontend && npx playwright test` (authenticated specs seed a local session token; the platform must be running)

---

## CI/CD integration

[`.github/workflows/devslm.yml`](.github/workflows/devslm.yml) runs the assistant inside CI/CD:

- **On pull requests** — AI code review, test generation + sandboxed run for changed Python files, and a quality/supply-chain scan, consolidated into a single PR comment.
- **On pushes to the default branch** — quality + dependency scan and the red-team harness (deploy-assist).

Configure the repository secrets `DEVSLM_API_URL` and either `DEVSLM_ADMIN_EMAIL` + `DEVSLM_ADMIN_PASSWORD` or a pre-issued `DEVSLM_API_TOKEN`.

---

## Security & safety

DevSLM is designed so that model output is never trusted blindly:

- **Input & output filtering** to mitigate prompt injection and leaked secrets.
- **Sandboxed execution** — generated tests run in a container started with `--network=none`.
- **Dependency & secret scanning** in the quality and security pipelines.
- **Human approval** required for sensitive tool execution, with an immutable **audit log**.
- **Runtime safeguard flags** toggled from the Security screen.
- **Model Context Protocol (JSON-RPC 2.0)** for controlled tool/repository access.

---

## Team & responsibilities

| Member | Role | Scope |
|---|---|---|
| **mohamed-amine-dev** | Frontend & Platform Development (React/TypeScript) | UI screens, design system and layout, API client, state management, and Playwright end-to-end coverage. |
| **ibrahimz-dev** | AI Backend & Agents (FastAPI, SLM integration, LangGraph, MCP and LLMOps) | Backend APIs, inference-gateway/SLM integration, LangGraph multi-agent workflows, MCP tooling, security/sandbox pipeline and LLMOps (benchmarking, tracing, adapter registry). |
