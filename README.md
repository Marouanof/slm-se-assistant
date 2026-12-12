# DevSLM

An AI software engineering platform for small language models (SLM). This repo is
the **course-project app**: real routing, real database, real security middleware,
real LangGraph orchestration, real MCP server, real Docker sandbox. Only model
inference is **mocked** (`mock-llm`), so the app runs with no GPU.

## Quickstart

```bash
cp .env.example .env
docker compose up --build
```

Then open:

| Service | URL |
| --- | --- |
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000/api/health |
| Mock inference | http://localhost:8001/v1/models |

Seeded user: `alex@devslm.app` / `password`.

## The demo (5 minutes)

1. **Dashboard** — KPIs from the DB, recent PRs, agent status, Pass@10 trend.
2. Click a PR → **Code Analysis** with that PR preselected; AI findings stream in.
3. **AI Agents** — chat with a specialist agent; tokens stream with a real TTFT delay.
4. **Tests** — generate, run in the Docker sandbox, commit.
5. **Models** — benchmark table, fine-tuning jobs, live loss curve, GPU polling.
6. **Evaluation** — metrics, ablations, export a Markdown report.
7. **DevOps** — pipeline steps + live logs; PROMOTE on production.
8. **Security** — approve the pending promotion; the DevOps environment updates.

## Architecture

```
frontend (React 18 + Vite + Tailwind + TanStack Query + Zustand)
        │  REST + SSE
backend  (FastAPI + SQLModel + LangGraph + httpx)  ──► mock-llm (FastAPI, /v1/*)
        │                                                │
        └──► postgres                                    └──► models/*.json
```

The boundary between `backend` and `mock-llm` is frozen in
[docs/contract.md](docs/contract.md). When the real model track ships, only
`mock-llm` is replaced.

## Layout

```
devslm/
├── docker-compose.yml     # frontend, backend, mock-llm, postgres
├── Makefile               # make dev | mock-check | test | e2e | screenshots
├── docs/contract.md       # the /v1/* contract (frozen)
├── frontend/              # React app, 8 screens
├── backend/               # FastAPI app (api, agents, security, mcp, llmops, db)
├── mock-llm/              # mocked inference + fixtures
└── models/                # benchmark.json, evaluation-runs.json (shared volume)
```

## Screens

Dashboard · Code Analysis · AI Agents · Tests · Models · Evaluation · DevOps · Security.

### Screenshots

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

## End-to-end demo

`make e2e` runs the 5-minute demo script (Playwright) against a running stack —
the same path a reviewer clicks through by hand:

```bash
docker compose up -d
make e2e
```

## Configuration

All configuration is via environment variables — see [.env.example](.env.example).
Notable knobs:

- `LLM_BASE_URL` — where the backend finds inference (`http://mock-llm:8001`).
- `MOCK_FAIL_RATE` — set `0.1` to have the mock randomly return errors for QA.
- `GITHUB_TOKEN` — `mock` uses bundled fixtures; anything else hits the live API.

## Local development (no Docker)

```bash
# mock-llm
cd mock-llm && pip install -r requirements.txt && uvicorn main:app --port 8001

# backend
cd backend && pip install -r requirements.txt && uvicorn main:app --reload --port 8000

# frontend
cd frontend && npm install && npm run dev
```

With `DATABASE_URL` unset the backend falls back to SQLite (`devslm.db`).

## Build phases

Phase 1 (foundation: shell, mock contract, API skeleton, design system) is in
place and runs end to end. Later phases deepen each screen — see the spec in
`prompt.md`.
