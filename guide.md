# DevSLM Platform Guide

A practical guide to the running DevSLM application: how to start it, what every screen does, where its data comes from, and what is simulated on purpose.

---

## 1. What DevSLM is

DevSLM is a course-project AI software engineering platform built around small language models (SLMs). It demonstrates an end-to-end workflow: inspect repositories and pull requests, review code with an AI agent, generate and sandbox-run tests, benchmark and fine-tune models, evaluate them, watch CI pipelines, and approve security-sensitive actions.

The design rule is strict: **everything is real except model inference**. Routing, the database, authentication middleware, LangGraph orchestration, the MCP tool server, SSE streaming, safeguard filters, approvals, audit logging, LLMOps tracing, health checks, and the Docker sandbox are implemented for real. Model calls go to `mock-llm`, a local FastAPI service that mimics the frozen `/v1/*` inference contract, so the app needs no GPU. See `docs/contract.md` for that boundary and `docs/realism-audit.md` for the verification record.

### Screens at a glance

| Sidebar label | Route | One-line purpose |
| --- | --- | --- |
| Dashboard | `/dashboard` | KPIs, recent PRs, agent status, Pass@10 trend, quality snapshot |
| Code Analysis | `/code` | Repository tree, code/diff viewer, static analysis, streaming AI review |
| AI Agents | `/agents` | Chat with six specialist agents over MCP tools |
| Tests | `/tests` | Generate, run in a Docker sandbox, and commit tests |
| Models | `/models` | Benchmark table, fine-tuning jobs, GPU stats, live loss curve |
| Evaluation | `/evaluation` | Metrics, ablations, latency trend, run evaluation, export report |
| DevOps | `/devops` | CI pipeline steps and logs, environments, promotions, auto-debug |
| Security | `/security` | Threat feed, safeguard toggles, tool console, approvals, audit log |

---

## 2. Running the platform

From the repository root:

```bash
cp .env.example .env        # optional for the default mock setup
docker compose up --build   # or: make dev
```

Open <http://localhost:3000>. Seed account: `alex@devslm.app` / `password` (used by the API login route; the UI itself does not require login).

| Service | URL | Role |
| --- | --- | --- |
| Frontend | `http://localhost:3000` | React 18 + Vite + Tailwind + TanStack Query + Zustand UI |
| Backend API | `http://localhost:8000/api/health` | FastAPI application, port 8000 |
| Mock inference | `http://localhost:8001/v1/models` | OpenAI-compatible mocked inference, port 8001 |
| PostgreSQL | `localhost:5432` | Persistent app data, database `devslm` |

Stop with `docker compose down`; `make down` also removes the database volume. `make logs` follows all service logs.

### Containers and startup order

| Service | Build source | Notes |
| --- | --- | --- |
| `postgres` | `postgres:16-alpine` | Health-checked with `pg_isready`; data in the `pgdata` volume |
| `mock-llm` | `mock-llm/` | Seeds `models/*.json` fixtures when missing, then serves `/v1/*` |
| `sandbox-image` | `backend/sandbox/` | One-shot build of `devslm-sandbox:latest`, then exits |
| `backend` | `backend/` | Waits for postgres + mock-llm health and the sandbox build; mounts `/var/run/docker.sock` |
| `frontend` | `frontend/` | Vite dev server inside `node:20-alpine` |

On startup the backend creates all tables and runs an idempotent seed: 1 user, 12 repositories, 20 pull requests, 10 threat events, 3 agent runs, 6 LLM traces, 3 CI workflow runs, 3 deployment environments, and baseline coverage. The dashboard's **Connect GitHub** action re-runs this seed if the data is empty.

### Data ownership

| Data | Stored in | Lifetime |
| --- | --- | --- |
| Users, repos, PRs, findings, runs, threats, approvals, settings, CI runs, environments | PostgreSQL (SQLite when `DATABASE_URL` is unset) | Persistent (`pgdata`) |
| Coverage values | `Setting` table, key `coverage::<file>` | Persistent |
| Benchmark table | `models/benchmark.json` | Shared volume |
| Evaluation runs | `models/evaluation-runs.json` | Shared volume, newest 20 kept |
| Fine-tuning jobs, GPU stats, generated test suites | In-memory in `mock-llm` / backend process | Reset on restart |
| Live GitHub repos and PRs | Synced into the same DB tables when a real token is configured | Persistent |

---

## 3. The global shell

All screens are nested in one layout (`frontend/src/components/Shell.tsx`) with a left sidebar, a top bar, and a scrollable content area.

- **Sidebar** — eight navigation links plus the "DevSLM / AI software eng." brand and a "mock inference · v0.1" footer. The active page is highlighted.
- **Top bar** — shows the page title, a repository selector, a model selector (`qwen-7b-lora`, `phi-3.5-mini`, `qwen-1.5b`), and a safeguards badge such as `6/6 active`.
- **Repository selection** — the top-bar selector writes `activeRepo` to the Zustand store. Dashboard and Code Analysis use it; other screens use the first repository. Clicking a PR on the Dashboard navigates to Code Analysis with `{ pr, repoId }` in router state, which takes priority over `activeRepo`.
- **Toast notifications** — bottom-right, auto-dismiss after ~3.2 seconds, used for commit, apply, promote, toggle, and approval actions.
- **Error boundary** — route-level render errors show a retry control and reset when you navigate.
- **Keyboard cursor** — the file tree (Code Analysis), agent list (AI Agents), and threat feed (Security) support ↑/↓ and Enter.
- **Polling** — agent status every 10 s, GPU stats every 5 s, threat counts/approvals every 5 s, pipeline runs every 5 s. React Query uses a 5 s stale time, one retry, and no refetch on window focus.

---

## 4. Page-by-page guide

### 4.1 Dashboard — `/dashboard`

**Purpose.** A landing overview of engineering activity and a launch point for the rest of the workflow.

**What you see**

- Four KPI tiles: **Repositories**, **PRs reviewed**, **Tests generated**, **Avg latency**. They link to Code Analysis, Tests, and Evaluation respectively.
- **Recent pull requests** for the active repository: each row shows the title, `repo · #number · author`, `+additions/-deletions`, and a severity pill. Clicking a row opens Code Analysis with that PR preselected.
- **Agents** panel showing each agent's live status (`running`/`idle`) and last-seen time; it polls every 10 seconds.
- **Pass@10 trend** line chart over the last seven evaluation runs.
- **Quality snapshot** tiles for coverage, vulnerabilities, complexity, and maintainability, linking to Code Analysis or Tests.
- When no repositories exist, a **Connect GitHub** card appears instead; the modal calls `POST /api/repos/connect` to seed 12 sample repositories, 20 PRs, and 10 security events.

**Data sources.** `GET /api/metrics/summary`, `GET /api/repos`, `GET /api/quality/summary`, `GET /api/agents/status`, `GET /api/evaluation/runs`, and `GET /api/repos/{id}/pulls?limit=5`.

**Try this.** Click the first PR row — you land on Code Analysis with that PR preselected; click **Start AI Review** to stream its findings.

---

### 4.2 Code Analysis — `/code`

**Purpose.** The main code-review workspace: browse a repository, inspect diffs, run static analysis, and get streaming AI review findings you can apply.

**What you see**

- **Files** tree on the left, built from `GET /api/repos/{id}/tree?ref=main`. Expand directories with the caret or the keyboard; selecting a file loads it from `GET /api/repos/{id}/files/{path}`.
- **Code / Diff** editor in the center (Monaco). A PR selector at the top right is populated from `GET /api/repos/{id}/pulls?limit=10` and starts at **Select a PR**; the diff is fetched only after an explicit selection. Navigating in from the Dashboard with a PR preselected is the only other way a diff loads. Changing repository clears the selection. If the selected file appears in the PR diff, a side-by-side diff editor shows original vs. modified; otherwise a read-only code editor is shown. The canonical demo file is `src/api/users.py`.
- **Quality tiles** for coverage, complexity, maintainability, and vulnerabilities. They show `—` until **Analyze Quality** is clicked, which runs `/api/quality/scan` and then reloads `/api/quality/summary`. Clicking a tile opens the report modal.
- **Static analysis** card: **Run Static Analysis** calls `/api/quality/adapters` and lists adapter results (`N issues` or `unavailable`); each row opens a detailed issues modal. The ESLint adapter shells out to `npx eslint`; SonarQube reports itself unavailable.
- **AI review** card: starts only when **Start AI Review** is clicked. It then opens `GET /api/analyze/stream?pr=<number>` as an SSE stream: a status frame, one finding per frame, then `done`. Each finding shows an ID, severity, message, `path:line · category`, and an **Apply** button. **Apply patch** calls `POST /api/fixes/apply`, computes a real git-blob SHA in the sandbox, marks the finding applied, writes an audit entry, and shows a toast with the branch (`ai-review/pr-<number>`).
- **Error states** are code-aware: model overload, model warming up, context exceeded, rate limiting, sandbox failure (with a log modal), and a generic retry. Static analysis and quality analysis have their own loading, empty, success, and retry states.

**Developer-controlled workflow.** Opening the page loads only the repository tree and existing PR list. Selecting a PR fetches only its diff. The three analysis actions are independent and never run automatically on page open, repository change, or PR change. Results are cached per PR and stay visible until that action is run again; changing PRs does not restart or mix results with a review already in progress.

**Data sources.** Repository tree/files/diff come from `github_app` — fixture files in mock mode, live GitHub REST API when a real token is configured. Findings are produced by `mock-llm` through the backend and persisted in the `Finding` table.

**Try this.** Open `/code`, pick PR 142, optionally click **Run Static Analysis** and **Analyze Quality**, then click **Start AI Review**, click **Apply** on a finding and **Apply patch**.

**Testing hook.** Append `?fail=MODEL_OVERLOADED` (or another contract code) to the URL, then click **Start AI Review** to force the analysis stream to fail deterministically. Retry reconnects the stream.

---

### 4.3 AI Agents — `/agents`

**Purpose.** Chat with six specialist agents (code-review, test-gen, debug, docs, refactor, devops) through their MCP tool allowlists.

**What you see**

- Left: an **Agents** list with status dots and a **MCP tools** card listing the selected agent's tools.
- Right: a chat panel with user messages on the right and agent messages on the left, a typing indicator while tokens arrive, and **Apply**/**Copy** buttons on agent replies. The composer accepts free text or slash commands.

**How chat works.** Sending a message calls `POST /api/agents/{id}/chat` with `{ threadId, messages }` and reads a POST-based SSE stream (`streamPost`). Tokens arrive as `{"delta": "..."}` frames and are appended character-by-character for a streaming effect. Input-filter hits arrive as a `blocked` frame; contract errors as an `error` frame; a final `usage` frame is recorded as an `LLMTrace` for the LLMOps metrics. Each agent sends an automatic greeting the first time it is selected.

**Interactions**

- Slash shortcuts: `/review` → "Review this PR for issues:", `/fix` → "Propose a fix for:", `/test` → "Generate tests for:".
- **Retry** repeats the last message; **New thread** clears context and re-greets.
- **Apply** posts `POST /api/fixes/apply` with `finding_id: "latest"` and the default target `src/api/users.py` (chat has no PR context).
- **Copy** writes the message to the clipboard.
- Agent messages containing fenced code are rendered with a copy button.

**Try this.** Select code-review, send `/review src/api/users.py`, watch the streamed answer, then click **Apply**.

---

### 4.4 Tests — `/tests`

**Purpose.** Generate tests from the AI model, execute them in an isolated Docker container, inspect coverage, and commit them to the review branch.

**What you see**

- **Coverage** card with a progress bar and an amber target marker at 80%, plus KPI tiles for coverage, assertions, and runtime.
- Four tabs: `unit`, `integration`, `api`, `regression`. Each row expands to show the generated test code.
- Header actions: **GENERATE** (temperature 0.2), **REGENERATE** (temperature 0.4), **RUN ALL**, and **COMMIT TESTS**.

**Execution flow.** **RUN ALL** opens `POST /api/tests/run/stream`. When the `sandbox_execution` safeguard is on, the backend runs `docker run --network=none --read-only --tmpfs /tmp -m 512m devslm-sandbox:latest`, pipes the generated test file into the container's stdin, and streams the real pytest/coverage stdout back as progress frames. The final `done` frame carries pass/fail counts, coverage, assertions, runtime, and `sandboxed: true`. Coverage is persisted to the `Setting` table. If Docker is unavailable, an explicit simulation fallback reports `sandboxed: false`; if the safeguard is off, tests run on the host without isolation.

**Interactions.** **COMMIT TESTS** calls `POST /api/tests/commit`, which computes a SHA-1-based commit hash and reports the display branch `ai-review/pr-142`. Generated suites are cached in memory per `file::type`; the regression tab is empty until a fix has been applied.

**Error states.** Sandbox failures show the accumulated log in a modal via the shared `ErrorState` component.

**Try this.** Click **RUN ALL**, watch the live progress log, then **COMMIT TESTS**.

---

### 4.5 Models — `/models`

**Purpose.** Compare SLM candidates and explore fine-tuning.

**Benchmark tab**

- Summary cards **Best value** (highest quality per dollar) and **Recommended** (highest quality).
- Task filter pills (`code-gen`, `completion`, `bug-detect`, `explain`, `refactor`, `test-gen`) plus a clear control.
- A table of models with code, tests, bug detection, latency, memory, and per-task cost; best values are bolded.
- **RE-RUN** is deliberately disabled: a real model server would be required. The benchmark numbers come from `models/benchmark.json` (dataset `swesmith-v1`).

**Fine-tuning tab**

- **Jobs** card: seeded jobs such as `job-001` (QLoRA · Qwen-7B, completed) and a training job. **NEW JOB** opens a form with name, base model, method, and r/alpha/learning-rate/epochs fields; submitting calls `POST /api/models/jobs` on the mock inference service.
- **GPU** card: VRAM, utilization, temperature, and power, polled every 5 seconds from `GET /api/models/gpu`.
- Selecting a job opens the **Loss curve** (150 steps streamed over ~30 s from `GET /api/models/jobs/{id}/loss`) and a **LoRA config** grid.

**Caveat.** Jobs and GPU stats are in-memory in `mock-llm`; restarting that container resets them. Benchmark data is a fixture, not a live measurement.

**Try this.** Switch to Fine-tuning, select the job with status `training`, and watch the loss curve stream.

---

### 4.6 Evaluation — `/evaluation`

**Purpose.** Inspect model evaluation metrics, compare ablations, run a new evaluation, and export a report.

**What you see**

- **Pipeline** stage buttons: `SLM → FT → Quant → Token → Agent → Task`. Selecting a stage filters the tables to that stage's metrics.
- Four KPI tiles: **Pass@10**, **Coverage**, **Bug F1**, **Latency** — click to open a scatter chart for that metric across runs.
- **Ablations** table showing before/after/delta for fine-tuning, quantization, prompt optimization, and multi-agent comparisons.
- **Latency p50 / p95** chart over the last seven runs.
- **Detailed metrics** table with columns chosen per stage, plus **RUN EVALUATION** and **EXPORT REPORT** actions. Clicking a row opens a run detail modal with a toggleable full metric dump.

**How a run works.** `POST /api/evaluation/run` calls the mocked model for each task instance, extracts generated code, executes it in the Docker sandbox, and computes real execution metrics (pass@10, unit-test pass rate, coverage, compile success, latency, TTFT, tokens/sec, cost). Semantic and hardware metrics that need labelled data or real telemetry are carried forward from the previous run. The new run is appended to `models/evaluation-runs.json`.

**Export.** `POST /api/evaluation/export` returns a Markdown report with a trend sparkline, ablation table, and metrics table, downloaded as `devslm-evaluation-report.md`.

**Try this.** Click **RUN EVALUATION**, then **EXPORT REPORT** and open the downloaded Markdown file.

---

### 4.7 DevOps — `/devops`

**Purpose.** Watch CI runs, inspect pipeline logs, manage deployment environments, and control auto-debugging.

**What you see**

- **Pipeline** card for the selected run (`run-9021` by default): steps `checkout → install → lint → build → test → scan → deploy`, each shown as done (green check), active (amber pulse), or pending, with an overall progress bar.
- **Step output** dark log panel streamed from `GET /api/ci/runs/{id}/logs?step=<step>`. Clicking a step selects its log stream.
- **Environments** card for `staging`, `canary`, and `production` with live health probes (2 s HTTP check), version, **Rollback**, and **Promote** (production only).
- **Automation** toggle: "Auto-trigger Debugging Agent on failure", persisted per repository via `PUT /api/repos/{id}/settings/auto-debug`.
- **Recent runs** table with conclusions; clicking a row opens a detail modal and switches the pipeline view to that run.

**Promotion flow.** **Promote** calls `POST /api/deploy/promote`, which does not deploy immediately — it creates a pending approval carrying the target environment and version. The environment version changes only after that approval is granted on the Security page. **Rollback** swaps the stored current and previous versions directly.

**Data sources.** CI runs are DB rows written by `POST /api/ci/webhook` (HMAC-signed when a real token is configured). Environment health is probed live over HTTP.

**Try this.** Click **Promote** on production, note the "pending approval" toast, then go to Security and approve it.

---

### 4.8 Security — `/security`

**Purpose.** Observe the security pipeline in action: blocked prompts, redacted secrets, tool violations, safeguard flags, human-in-the-loop approvals, and the audit trail.

**What you see**

- Four clickable KPI tiles: **Blocked prompts**, **Secrets filtered**, **Tool violations**, **Unsafe outputs**. Clicking one filters the threat feed; clicking again clears it.
- **Threat feed**: up to 12 events (from 10 seeded events plus live ones), streamed from `GET /api/security/threats` (SSE) and refreshed from the DB every 2 s. Rows expand to show raw input, detector, action, agent, and category. Supports ↑/↓ and Enter.
- **Safeguards** card: six toggles — `input_validation`, `output_filter`, `sandbox_execution`, `tool_allowlist`, `human_in_loop`, `audit_logging`. Changes take effect immediately; no restart needed.
- **Tool call console**: choose `deploy`, `rollback`, `read_logs`, or `apply_patch`, then **RUN TOOL CALL**. It shows whether human-in-the-loop is active. The simulated deploy payload deliberately contains a fake AWS key so the output filter has something to redact.
- **Pending approvals**: each row shows the ID, agent, tool, and payload, with **APPROVE** and **DENY** buttons.
- **Audit log**: latest 20 actions with agent and tool names.

**The six-stage pipeline.** Every tool call through the console or the MCP `POST /mcp/call` route passes through: input filter → tool allowlist → human approval for destructive tools → sandbox execution → output filter/redaction → audit log. Blocked or flagged calls write a `ThreatEvent` that appears in the live feed. Approving a `deploy` approval applies the pending version change to the DevOps environment.

**Try this.** In DevOps, promote production; return here, find the pending approval, click **APPROVE**, and confirm the environment version changed. Then run the `deploy` tool call to see redaction and approval gating.

---

## 5. A five-minute demo walkthrough

1. **Dashboard** — click the first PR in *Recent pull requests*.
2. **Code Analysis** — click **Start AI Review** to stream findings; select `src/api/users.py`; click **Apply** → **Apply patch**.
3. **AI Agents** — choose code-review, send `/review src/api/users.py`, click **Apply** on the reply.
4. **Tests** — click **RUN ALL**, then **COMMIT TESTS**.
5. **Models** — open Fine-tuning, select the training job, watch the loss curve; check GPU polling.
6. **Evaluation** — click **RUN EVALUATION**, then **EXPORT REPORT**.
7. **DevOps** — click **Promote** on production; note the pending approval.
8. **Security** — approve the pending promotion; verify the DevOps environment version updated.

The same path is automated by `make e2e` (`frontend/e2e/demo.spec.ts`). Screenshots of every screen are in `docs/screenshots/` and can be regenerated with `make screenshots`.

---

## 6. Configuration

Configuration lives in `.env` (gitignored) and in `docker-compose.yml`. Copy `.env.example` as a starting point.

| Variable | Used by | Meaning |
| --- | --- | --- |
| `GITHUB_TOKEN` | backend | `mock` (or empty) uses deterministic fixtures; any other value enables live GitHub REST calls |
| `LLM_BASE_URL` | backend | Where the backend finds inference (default `http://localhost:8001`) |
| `MOCK_FAIL_RATE` | mock-llm | Probability (0–1) of random contract errors; `0.0` disables |
| `DATABASE_URL` | backend | PostgreSQL in compose; falls back to SQLite `devslm.db` locally |
| `JWT_SECRET`, `JWT_EXPIRE_MINUTES` | backend | JWT signing and lifetime |
| `MODELS_DIR` | backend, mock-llm | Shared directory for `benchmark.json` and `evaluation-runs.json` |
| `SANDBOX_IMAGE` | backend | Image used for isolated test execution |
| `VITE_API_BASE_URL` | frontend | Backend base URL (default `http://localhost:8000`) |
| `VITE_LLM_BASE_URL` | frontend | Present in compose but not used by the current UI |
| `AGENTS_POLL_MS`, `GPU_POLL_MS`, `THREATS_POLL_MS`, `PIPELINE_POLL_MS` | frontend | Polling intervals in milliseconds |

Compose uses `GITHUB_TOKEN: ${GITHUB_TOKEN:-mock}`, so the value in `.env` controls the mode. With a real token, `GET /api/repos` lists the token owner's repositories and syncs them into the database so tree, file, PR, and diff routes continue to work by repository ID. Public repositories are listed first. A token needs **Contents: read** and **Pull requests: read** for tree/file/PR views; private repositories without those permissions return a `GITHUB_ERROR` (502) with a clear message. If you change the token in `.env`, recreate the backend container: `docker compose up -d --build backend`.

**Never commit real tokens.** Keep them in `.env`; rotate any token that has been pasted into chat, a ticket, or a tracked file.

### Failure injection

Add `?fail=<CODE>` to the page URL to force a contract error on Code Analysis streaming and Agents chat. Supported codes: `MODEL_OVERLOADED`, `MODEL_NOT_READY`, `CONTEXT_EXCEEDED`, `RATE_LIMITED`, `SANDBOX_FAILED`, `INTERNAL`. `INTERNAL` also maps to a generic error. The `MOCK_FAIL_RATE` variable injects errors randomly instead.

---

## 7. Developer reference

### Commands

| Command | What it does |
| --- | --- |
| `make dev` / `make up` | `docker compose up --build` |
| `make build` | Build images without starting |
| `make down` / `make clean` | Stop the stack; `clean` also removes the volume and orphans |
| `make logs` | Follow the last 100 log lines from all services |
| `make mock-check` | curl smoke test of mock and backend health endpoints |
| `make test` | Backend pytest plus frontend `tsc --noEmit` |
| `make lint` | Ruff on backend; typecheck on frontend |
| `make contract-test` | Assert the frozen `/v1/*` contract (mock-llm must be running) |
| `make e2e` | Run the Playwright demo against the running stack |
| `make screenshots` | Regenerate the eight screenshots in `docs/screenshots/` |

### API map

All routes are served by the backend on port 8000; mock inference routes are on port 8001.

| Area | Endpoints |
| --- | --- |
| Core | `GET /api/health`, `GET /api/ops/summary` |
| Auth | `POST /api/auth/login`, `GET /api/auth/me` (JWT-protected), `POST /api/auth/logout` |
| Repos | `GET /api/repos`, `POST /api/repos/connect`, `GET /api/repos/{id}/tree`, `GET /api/repos/{id}/files/{path}`, `GET /api/repos/{id}/pulls`, `GET /api/repos/{id}/pulls/{pr}/diff`, `PUT /api/repos/{id}/settings/auto-debug` |
| Metrics | `GET /api/metrics/summary` |
| Agents | `GET /api/agents`, `GET /api/agents/status`, `POST /api/agents/workflow/run` (SSE), `GET /api/agents/{id}/tools`, `POST /api/agents/{id}/chat` (POST SSE) |
| Analyze | `POST /api/analyze`, `GET /api/analyze/stream` (SSE), `POST /api/fixes/apply` |
| Tests | `GET /api/coverage`, `GET /api/tests`, `POST /api/tests/generate`, `POST /api/tests/run`, `POST /api/tests/commit`, `POST /api/tests/run/stream` (POST SSE) |
| Quality | `GET /api/quality/summary`, `GET /api/quality/scan`, `GET /api/quality/adapters` |
| Security | `GET /api/security/counts`, `GET /api/security/threats` (SSE), `GET /api/security/safeguards`, `PUT /api/security/safeguards/{name}`, `GET /api/security/approvals`, `POST /api/security/approvals/{id}/approve`, `POST /api/security/approvals/{id}/deny`, `GET /api/security/audit`, `POST /api/security/check-input`, `POST /api/security/simulate-tool` |
| CI | `GET /api/ci/runs`, `GET /api/ci/pipelines/{id}`, `GET /api/ci/runs/{id}/logs` (SSE), `GET /api/ci/pipelines/{id}/detail`, `POST /api/ci/webhook` |
| Deploy | `GET /api/deploy/environments`, `POST /api/deploy/promote`, `POST /api/deploy/rollback` |
| Models | `GET /api/models/benchmark`, `GET/POST /api/models/jobs`, `GET /api/models/gpu`, `GET /api/models/available`, `GET /api/models/jobs/{id}/loss` (SSE) |
| Evaluation | `GET /api/evaluation/runs`, `GET /api/evaluation/runs/{id}`, `POST /api/evaluation/run`, `POST /api/evaluation/export` |
| MCP | `GET /mcp/tools`, `POST /mcp/call` |
| Mock inference | `POST /v1/chat/completions`, `GET /v1/models`, `GET /v1/gpu/stats`, `GET/POST /v1/jobs`, `GET /v1/jobs/{id}/loss`, `GET /health` |

### Streaming

There are two mechanisms: GET-based `EventSource` (`useSSE`) for analyze stream, CI logs, loss curve, and threat feed; and POST-based `streamPost` for agent chat and test runs. Both interpret JSON frames in `data:` lines, terminate on `[DONE]`, and convert mid-stream `{error:{code,...}}` frames into typed `ApiError`s that the `ErrorState` component renders.

### Where the code lives

| Area | Location |
| --- | --- |
| Screens, router, shared components | `frontend/src/screens/`, `App.tsx`, `components/`, `store/useAppStore.ts` |
| API client, hooks, types | `frontend/src/api/client.ts`, `queries.ts`, `types.ts` |
| Backend routes | `backend/api/`, `backend/mcp/`, `backend/integrations/ci_webhook.py` |
| AI orchestration | `backend/agents/`, `backend/agents/llm_client.py` |
| Security pipeline and sandbox | `backend/security/`, `backend/sandbox/` |
| Data and seed | `backend/db/models.py`, `backend/db/seed.py` |
| Mock inference and contract | `mock-llm/`, `docs/contract.md` |
| Fixtures | `mock-llm/fixtures/`, `backend/integrations/fixtures/`, `models/` |
| Tests and verification | `backend/tests/`, `scripts/contract_test.py`, `frontend/e2e/`, `docs/realism-audit.md` |

---

## 8. What is real, what is simulated, and known limits

**Real:** database persistence, JWT helpers, bcrypt hashes, safeguard filtering, human approvals, append-only audit log, LangGraph orchestration, MCP allowlists, SSE transport, LLMOps tracing, health checks, HTTP environment probes, HMAC webhook verification (live mode), Docker sandbox execution with no network and read-only filesystem, and live GitHub reads when a token is configured.

**Deliberately mocked (the only six allowed mocks):** chat completions, model list, job list/creation and loss stream, GPU stats, benchmark data, and evaluation-run fixture data. All of these are confined to `mock-llm/` and `models/*.json`.

**Simulated or display-only, by design:**

- Git operations: applying a fix and committing tests compute hashes but do not write to a real git repository; branch names are display strings.
- Auth: the UI does not log in and does not send an `Authorization` header; only `GET /api/auth/me` enforces JWT.
- Fine-tuning jobs, GPU stats, and generated test suites live in memory and reset on restart.
- Benchmark numbers are fixture data; new evaluation runs compute execution metrics for real but carry seven semantic/hardware metrics forward from fixtures.
- `post_pr_comment` exists but is not reachable from any route or tool dispatcher.
- In live GitHub mode the webhook HMAC secret reuses the PAT rather than a separate webhook secret; webhook verification is skipped in mock mode.
- The frontend container runs the Vite dev server, not a production build.
- Two security KPI tiles (`Secrets filtered` and `Unsafe outputs`) map to the same `output_redacted` threat category.
- Table names are lowercase class names (e.g. `pullrequest`) rather than snake_case plurals.

**Sandbox fallback:** if Docker is unavailable, test execution falls back to a simulation that reports `sandboxed: false`; turning off the `sandbox_execution` safeguard runs tests on the host without isolation. Treat those results as non-isolated.

---

## 9. Troubleshooting

| Symptom | Check |
| --- | --- |
| Frontend shows no repos | With `GITHUB_TOKEN=mock`, click **Connect GitHub** on the Dashboard to seed; with a real token, confirm it can list repositories (`GET /api/repos`) |
| Private GitHub repo tree/PRs return 502 `GITHUB_ERROR` | Grant the token **Contents: read** and **Pull requests: read** for that repository, then recreate the backend container |
| Token change has no effect | `GITHUB_TOKEN` is read at backend startup; run `docker compose up -d --build backend` |
| Sandbox failure in Tests | Confirm `devslm-sandbox:latest` exists and the backend can reach `/var/run/docker.sock`; check the sandbox log modal |
| Evaluation run shows carried metrics | Expected: those metrics need labelled data or hardware telemetry from the real model track |
| `?fail=` code does nothing | It is supported only on Code Analysis streaming and Agents chat; on Code Analysis, click **Start AI Review** first |
| Jobs/GPU reset | They are in-memory in `mock-llm`; a restart clears them |
| Database out of sync after schema changes | `make down` removes the `pgdata` volume; the next start re-seeds from scratch |
