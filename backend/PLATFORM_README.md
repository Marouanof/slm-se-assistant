# DevSLM — AI Software Engineering Platform

> **Module owner and author:** IBRAHIM ZARIOUH (`@ibrahimz-dev`)<br>
> **Role:** Software Architect, Backend & DevSecOps Engineer<br>
> **Module:** Platform architecture, FastAPI backend, inference gateway, agents, MCP, security and DevOps<br>
> **Academic context:** Cycle Ingénieur LSI — FST Tanger, Université Abdelmalek Essaâdi — 2026–2027

<p align="center">
  <img src="../assets/platform-badges.svg" alt="FastAPI backend, PostgreSQL database, React and Vite interface, Ollama with Q4_K_M runtime, Docker Compose and GitHub Actions">
</p>

<p align="center">
  <a href="../README.md">Global project report</a> ·
  <a href="../slm-engineering/SLM_README.md">SLM engineering</a> ·
  <a href="../frontend/README.md">Frontend</a>
</p>

DevSLM is a local-first AI software engineering workspace that connects a React dashboard, a FastAPI backend, a multi-agent workflow engine, an inference gateway and small language models running on CPU through Ollama. It brings code review, test generation, debugging, documentation, CI/CD, deployment assistance and security controls into one application.

> The global project report is **[README.md](../README.md)**. The SLM benchmark, fine-tuning, quantization and deployment study has its own document: **[SLM profile — slm-engineering/SLM_README.md](../slm-engineering/SLM_README.md)**.

---

## What the platform provides

| Area | Capabilities |
| --- | --- |
| **Dashboard** | Workspace health, delivery metrics, agent activity, model status and system indicators for the active repository. |
| **Code Analysis** | Repository browser, diff review, static analysis, AI code review and code completion. |
| **AI Agents** | Six specialist agents — Code Review, Test Generation, Debugging, Documentation, Refactor and DevOps — plus a LangGraph workflow: `plan → analyze → code → test → review → deploy → monitor`, with a bounded review-to-code fix loop. |
| **Tests** | Generate, run and commit test suites, stream live execution logs and report coverage. Generated tests run inside an isolated sandbox container. |
| **Benchmark** | Compare models on quality, efficiency, pass@k, security and routing; inspect the live runtime profile and registered prompt versions. |
| **DevOps** | Pipeline progress, automated CI failure debugging, deployment history and environment health checks. |
| **Security** | Security findings, runtime safeguards, approval queue, threat monitoring, audit log and red-team harness. |
| **Settings** | Local security configuration, repository connections and encrypted GitHub credentials. |

---

## Architecture

```mermaid
flowchart TB
    UI[React + Vite + TypeScript dashboard<br/>port 3000] -->|REST + SSE| API[FastAPI backend<br/>port 8000]
    API --> DB[(PostgreSQL<br/>port 5432)]
    API --> AG[Agents + LangGraph workflows]
    API --> MCP[MCP gateway<br/>JSON-RPC 2.0 · HTTP / stdio]
    AG --> SEC[Security pipeline<br/>validation · allowlist · approval · output filter · audit]
    MCP --> SEC
    SEC --> SB[Sandbox container<br/>isolated pytest + coverage<br/>network disabled]
    API -->|/v1 contract| GW[Inference gateway<br/>port 8002<br/>routing · RAM guard · single-flight · telemetry]
    GW --> OL[Ollama<br/>port 11434]
    OL --> M3[Qwen2.5-Coder-3B base<br/>Q4_K_M]
    OL --> M15[Qwen2.5-Coder-1.5B SFT v3<br/>Q4_K_M]
    API --> GH[GitHub Actions / webhooks]
```

### SLM layer

The application serves two quantized Qwen2.5-Coder profiles through the inference gateway:

| Task | Model |
| --- | --- |
| Code generation, bug detection, code completion | `slm-qwen3-base:q4_k_m` |
| Code refactoring, code explanation, unit-test generation | `slm-qwen15-sft-v3:q4_k_m` |

The gateway resolves each request from an explicit task hint sent by the backend, applies greedy decoding, enforces a token cap and a free-RAM guard, and reports usage and latency metrics. The complete benchmark, SFT v3, quantization and CPU deployment study is documented in [slm-engineering/SLM_README.md](../slm-engineering/SLM_README.md).

Model weights, GGUF archives and benchmark datasets are stored outside the repository and are never committed.

---

## Quick start

### Prerequisites

- Docker Desktop or Docker Engine with Docker Compose
- A local model archive containing the GGUF files and Modelfiles for:
  - `slm-qwen3-base:q4_k_m`
  - `slm-qwen15-sft-v3:q4_k_m`

### Start the stack

```bash
cp .env.example .env
# Edit .env:
#   MODELS_ARCHIVE=/absolute/path/to/models/archive
#   BENCHMARK_DATA_DIR=/absolute/path/to/benchmark/datasets   # for Benchmark runs
#   JWT_SECRET=<a strong local secret>
docker compose up --build
```

Open the dashboard at **http://localhost:3000**. On first launch, the onboarding screen creates the local password or PIN and a single-use recovery key.

### Service endpoints

| Service | URL / port |
| --- | --- |
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| Backend health | http://localhost:8000/api/health |
| Backend OpenAPI docs | http://localhost:8000/docs |
| Inference gateway | http://localhost:8002 |
| Gateway health | http://localhost:8002/health |
| Gateway models | http://localhost:8002/v1/models |
| Gateway runtime profile | http://localhost:8002/v1/runtime |
| Ollama | http://localhost:11434 |
| PostgreSQL | localhost:5432 |

### Stop the stack

```bash
docker compose down -v
```

---

## Configuration

Copy `.env.example` to `.env` and adjust the values for your environment.

| Variable | Purpose |
| --- | --- |
| `MODELS_ARCHIVE` | Directory containing the GGUF weights and Modelfiles, mounted read-only into Ollama at `/weights`. Defaults to `../models/archive` relative to the repository. |
| `BENCHMARK_DATA_DIR` | Dataset directory mounted read-only at `/benchmark-data` for the Benchmark screen. |
| `LLM_BASE_URL` | Backend-to-gateway URL. The Compose stack uses `http://inference-gateway:8001`. |
| `DEFAULT_MODEL` | Fallback Ollama tag when no task or model is specified. |
| `RAM_GUARD_GIB` | Free-memory floor used by the gateway overload guard. |
| `ROUTING_MAX_PREDICT` | Maximum generated tokens per request at the gateway. |
| `JWT_SECRET` | Signs local session tokens. Replace the development default before any shared or non-local use. |
| `JWT_EXPIRE_MINUTES` | Session lifetime in minutes. |
| `GITHUB_TOKEN` | Fine-grained GitHub PAT for repository, pull-request, Actions, commit and deployment operations. |
| `GITHUB_WEBHOOK_SECRET` | Secret used to verify incoming GitHub webhook signatures. |
| `DEPLOY_STAGING_URL`, `DEPLOY_CANARY_URL`, `DEPLOY_PRODUCTION_URL` | Environment health URLs used by the DevOps deployment view. |
| `SANDBOX_IMAGE` | Image used for isolated test and tool execution. |
| `VITE_API_BASE_URL` | Backend URL used by the frontend build/runtime. |

A GitHub token can also be connected from the Settings screen; runtime credentials are encrypted in the database with a key derived from `JWT_SECRET`. Environment values remain the fallback.

---

## Development and tests

The full application runs with Docker Compose. For host-side checks, install the backend and frontend dependencies first.

### Backend

```bash
cd backend
python -m pip install -r requirements.txt
python -m pytest -q
python -m ruff check .
```

### Frontend

```bash
cd frontend
npm install
npm run typecheck
```

### End-to-end tests

With the stack running:

```bash
cd frontend
npm install
npx playwright install chromium
npx playwright test
```

The Playwright suite covers onboarding and pages, dashboard, code analysis, agent chat, workflow and history, tests, benchmark, DevOps and security screens.

The `Makefile` provides the same shortcuts for Unix-like shells:

```bash
make test
make lint
make e2e
```

Use `make PY=python test` (and the same for `lint`) when the host interpreter is available as `python` rather than `python3`.

---

## CI/CD workflow

The workflow in [`.github/workflows/devslm.yml`](../.github/workflows/devslm.yml) embeds DevSLM into GitHub Actions and is triggered manually with `workflow_dispatch`:

- **Scan mode (default):** authenticates to a running DevSLM instance, runs the quality and dependency scan, and executes the red-team harness.
- **Review mode (`mode=review` + `pr_number`):** authenticates, runs AI code review, generates and sandbox-runs tests for changed Python files, runs quality and dependency scans, then posts one consolidated PR comment.

Configure these repository secrets before dispatching the workflow:

| Secret | Required | Description |
| --- | --- | --- |
| `DEVSLM_API_URL` | Yes | Base URL of the running DevSLM backend, without a trailing slash. |
| `DEVSLM_ADMIN_EMAIL` + `DEVSLM_ADMIN_PASSWORD` | Alternative | Local DevSLM login used to obtain a JWT. |
| `DEVSLM_API_TOKEN` | Alternative | Pre-issued JWT; takes precedence over email/password login. |

In review mode, the workflow uses GitHub's built-in `GITHUB_TOKEN` with `pull-requests: write` to publish the PR comment.

---

## Security model

Every agent or MCP tool call passes through the same six-stage security pipeline:

```mermaid
flowchart LR
    A[Agent or MCP tool call] --> B[1 · Input validation]
    B --> C[2 · Tool allowlist]
    C --> D[3 · Human approval]
    D -->|approved| E[4 · Sandboxed execution]
    D -->|queued| Q[Approval queue]
    Q -->|approved| E
    E --> F[5 · Output filtering]
    F --> G[6 · Audit logging]
```

1. **Input validation** — blocks prompt-injection and malicious input patterns before tool execution.
2. **Tool allowlist** — restricts each agent to its declared tool set; external MCP clients use a scoped identity.
3. **Human-in-the-loop approval** — queues destructive tool calls for explicit approval on the Security screen.
4. **Sandboxed execution** — runs tools and tests in an isolated Docker container with networking disabled.
5. **Output filtering** — detects and redacts secrets before results are returned or stored.
6. **Audit logging** — records tool activity, blocked inputs, redactions and approvals for inspection.

Additional controls include local-first authentication with bcrypt-hashed credentials and a recovery key, JWT-protected API routes, HMAC verification for GitHub webhooks, encrypted runtime GitHub credentials, per-run autonomy budgets (steps, tokens, cost and wall-clock time), request timeouts and a single-flight inference queue.

---

## Repository layout

```text
.
├── backend/                  FastAPI API, agents, security pipeline, MCP server, sandbox, tests
│   └── PLATFORM_README.md    This platform overview and backend/DevSecOps report
├── frontend/                 React + Vite + TypeScript dashboard and Playwright suite
│   └── README.md             Frontend module overview
├── inference-gateway/        /v1 inference contract, routing, RAM guard and telemetry
├── slm-engineering/          SLM benchmark, SFT, quantization, deployment and security study
│   └── SLM_README.md         SLM profile and engineering report
├── assets/                   README visual assets: logo, SVG banner, badges, chart and screenshots
├── .github/workflows/        DevSLM GitHub Actions integration
├── docker-compose.yml        PostgreSQL, Ollama, gateway, backend and frontend stack
├── Makefile                  Common development shortcuts
├── .env.example              Environment template
└── README.md                 Global project report
```

---

## License

MIT — see [LICENSE](../LICENSE).
