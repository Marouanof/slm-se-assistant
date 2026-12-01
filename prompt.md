# ROLE

You are a senior full-stack engineer. You will build **DevSLM**, a course-project AI software engineering platform, end to end. You will deliver a **fully working app** with a **mock inference layer** standing in for real language models (the model track is being built separately by a teammate). Every UI element must be real and interactive — no "coming soon" placeholders. Only the `/v1/*` inference endpoints are mocked.

The final deliverable must run with:

```
docker compose up
```

…and open to a working app at `http://localhost:3000`.

---

# OBJECTIVE

Build an AI software engineering platform with these 8 screens:

1. **Dashboard** — overview KPIs, recent PRs, agent status, pass@10 trend
2. **Code Analysis** — file tree, diff viewer, AI review panel, quality metrics
3. **AI Agents** — 6 specialist agents, MCP tool allowlist, streaming chat
4. **Tests** — generated tests (unit/integration/API/regression), coverage, commit
5. **Models** — SLM benchmark table + fine-tuning jobs (reads static JSON)
6. **Evaluation** — metrics, ablations, detailed table, export report
7. **DevOps** — CI/CD pipeline steps, environments, recent runs
8. **Security** — threat feed, 6 safeguard toggles, human approval gates, audit log

The app must be **production-shaped**: real database, real routing, real security middleware, real LangGraph orchestration, real MCP server, real sandbox. Only model inference is mocked.

---

# NON-NEGOTIABLE TECH STACK

**Frontend**
- React 18 + TypeScript + Vite
- Tailwind CSS (no CSS modules, no styled-components)
- TanStack Query (polling: agents status, GPU stats)
- Zustand (global state: active repo, active model, active view)
- Native `EventSource` for SSE streams (chat, job loss, threat feed, pipeline logs)
- Monaco Editor for read-only code preview
- React Router v6 for routes

**Backend**
- FastAPI (Python 3.11)
- SQLModel + SQLite (dev) / Postgres (prod compose) — models: `User`, `Repository`, `PullRequest`, `Finding`, `AgentRun`, `ThreatEvent`, `AuditLog`, `Approval`
- LangGraph for agent orchestration
- `httpx` for GitHub API calls
- Pydantic v2 for schemas
- Server-Sent Events via `sse-starlette`
- Docker for the sandbox (test runner, patch applier)

**Mock layer** (replaced later)
- FastAPI app on port 8001 that implements the `/v1/*` contract exactly as specified below
- Deterministic responses so E2E tests don't flake
- Reads `models/benchmark.json` and `models/evaluation-runs.json` if present, otherwise serves baked-in fixtures

**Infrastructure**
- `docker-compose.yml` with 4 services: `frontend`, `backend`, `mock-llm`, `postgres`
- `.env.example` with `LLM_BASE_URL=http://mock-llm:8001`, `GITHUB_TOKEN=mock`, etc.
- Single `Makefile` with `make dev`, `make test`, `make e2e`

**Design system**
- Monospace throughout: `ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`
- Palette: `neutral-50` background, `neutral-900` primary, `neutral-200` borders, `neutral-500` muted text
- Amber `#f59e0b` for warnings, red `#ef4444` for critical, emerald `#10b981` for success
- No rounded corners above `rounded-xl` (12px). Buttons use `rounded-lg` (8px).
- All caps labels use `tracking-[0.12em]` to `tracking-[0.2em]`
- Dark tiles use `bg-neutral-900 text-white`; the sidebar active item uses the same
- Transitions: 120ms ease for hover, 80ms for press, 220ms for view transitions
- No animations longer than 300ms

---

# REPO STRUCTURE (create exactly this)

```
devslm/
├── docker-compose.yml
├── Makefile
├── .env.example
├── README.md
├── docs/
│   └── contract.md
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   ├── index.html
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/
│       │   ├── client.ts             # fetch wrapper + SSE helpers
│       │   ├── types.ts              # generated from backend OpenAPI
│       │   └── queries.ts            # TanStack Query hooks
│       ├── store/
│       │   └── useAppStore.ts        # Zustand
│       ├── components/
│       │   ├── Shell.tsx             # sidebar + topbar
│       │   ├── Sidebar.tsx
│       │   ├── Topbar.tsx
│       │   ├── KpiTile.tsx
│       │   ├── Pill.tsx
│       │   ├── Card.tsx
│       │   ├── CodeBlock.tsx
│       │   ├── Toast.tsx
│       │   └── Toggle.tsx
│       ├── screens/
│       │   ├── Dashboard.tsx
│       │   ├── CodeAnalysis.tsx
│       │   ├── Agents.tsx
│       │   ├── Tests.tsx
│       │   ├── Models.tsx
│       │   ├── Evaluation.tsx
│       │   ├── DevOps.tsx
│       │   └── Security.tsx
│       └── lib/
│           ├── format.ts
│           └── sse.ts                # EventSource hook
├── backend/
│   ├── pyproject.toml
│   ├── main.py
│   ├── api/
│   │   ├── repos.py
│   │   ├── analyze.py
│   │   ├── agents.py
│   │   ├── tests.py
│   │   ├── quality.py
│   │   ├── models.py
│   │   ├── evaluation.py
│   │   ├── ci.py
│   │   ├── deploy.py
│   │   └── security.py
│   ├── agents/
│   │   ├── graph.py
│   │   ├── code_review.py
│   │   ├── test_gen.py
│   │   ├── debug.py
│   │   ├── docs.py
│   │   ├── devops.py
│   │   └── llm_client.py
│   ├── mcp/
│   │   └── server.py
│   ├── security/
│   │   ├── input_filter.py
│   │   ├── output_filter.py
│   │   ├── sandbox.py
│   │   ├── allowlist.py
│   │   ├── approval.py
│   │   └── audit.py
│   ├── integrations/
│   │   ├── github_app.py
│   │   └── ci_webhook.py
│   ├── llmops/
│   │   └── tracing.py
│   └── db/
│       ├── models.py
│       └── session.py
├── mock-llm/
│   ├── main.py
│   └── fixtures/
│       ├── benchmark.json
│       ├── evaluation-runs.json
│       └── chat_responses.json
└── models/
    ├── benchmark.json                # written by mock initially
    └── evaluation-runs.json          # written by mock initially
```

---

# THE CONTRACT (freeze this; it's the boundary between app and mock)

The mock server implements the following exactly. **The app never calls anything except these.**

## `POST /v1/chat/completions` — OpenAI-compatible, SSE streaming

Request:
```json
{
  "model": "qwen-7b-lora",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "stream": true,
  "max_tokens": 2048,
  "temperature": 0.2
}
```

Streamed response (one JSON per `data:` line, terminated by `data: [DONE]`):
```
data: {"choices":[{"delta":{"content":"Found "}}]}
data: {"choices":[{"delta":{"content":"1 critical"}}]}
data: {"choices":[{"delta":{"content":" issue..."}}]}
data: {"usage":{"prompt_tokens":842,"completion_tokens":61,"latency_ms":1240,"ttft_ms":240}}
data: [DONE]
```

The `usage` object on the final chunk is mandatory. Every agent call must emit it — this feeds LLMOps and evaluation.

## `GET /v1/models`
```json
{
  "models": [
    {"id":"qwen-7b-lora", "ready":true, "quant":"int8", "ctx":8192},
    {"id":"phi-3.5-mini", "ready":true, "quant":"fp16", "ctx":4096},
    {"id":"qwen-1.5b",    "ready":false,"quant":"int4", "ctx":8192}
  ]
}
```

## `GET /v1/gpu/stats`
```json
{"vramUsed":18.2,"vramTotal":24,"utilPct":94,"tempC":68,"powerW":310,"ts":"2026-11-28T10:00:00Z"}
```

## `GET /v1/jobs`
```json
{
  "jobs": [
    {"id":"job-001","name":"QLoRA · Qwen-7B","baseModel":"qwen-7b","method":"qlora",
     "status":"completed","progress":100,
     "config":{"r":16,"alpha":32,"lr":2e-4,"epochs":3},
     "createdAt":"...","completedAt":"..."}
  ]
}
```

## `POST /v1/jobs`
Accepts `{name, baseModel, method, config}` and enqueues. Returns the job.

## `GET /v1/jobs/:id/loss` — SSE
```
data: {"step":10,"loss":2.41}
data: {"step":20,"loss":2.12}
...
data: [DONE]
```

## Static files (read by app, written by mock)

`GET /api/models/benchmark` → reads `models/benchmark.json`:
```json
{
  "lastRun":"2026-11-28T10:00:00Z",
  "dataset":"swesmith-v1",
  "tasks":["code-gen","completion","bug-detect","explain","refactor","test-gen"],
  "models":[
    {"name":"Qwen2.5-7B","params":"7B","code":92,"tests":88,"bugs":85,
     "latencyMs":1200,"vramGB":8.4,"costPerTask":0.11,"best":true},
    {"name":"Qwen2.5-1.5B","params":"1.5B","code":76,"tests":71,"bugs":70,
     "latencyMs":400,"vramGB":2.1,"costPerTask":0.03,"best":false},
    {"name":"Phi-3.5-mini","params":"3.8B","code":84,"tests":79,"bugs":77,
     "latencyMs":800,"vramGB":4.2,"costPerTask":0.07,"best":false}
  ]
}
```

`GET /api/evaluation/runs` → reads `models/evaluation-runs.json`:
```json
{
  "runs":[
    {
      "id":"run-0042","model":"qwen-7b-lora","dataset":"swesmith-v1",
      "metrics":{
        "passAt10":0.87,"unitTestPassRate":0.94,"coverage":0.87,
        "bugPrecision":0.86,"bugRecall":0.82,"bugF1":0.84,
        "vulnDetection":0.79,"compileSuccess":0.98,"hallucinationRate":0.03,
        "latencyMs":1200,"ttftMs":240,"tokensPerSec":48,
        "inputTokens":1840,"outputTokens":412,"costPerTask":0.11,
        "vramGB":8.4,"energyWh":0.021
      },
      "ablations":{
        "baseVsFineTuned":{"before":0.61,"after":0.87,"deltaPct":42},
        "fp16VsInt8":{"before":1.20,"after":0.80,"deltaPct":-33},
        "standardVsOptimizedPrompt":{"before":1840,"after":1120,"deltaPct":-39},
        "singleVsMultiAgent":{"before":0.72,"after":0.87,"deltaPct":21}
      },
      "createdAt":"2026-11-28T10:00:00Z"
    }
  ]
}
```

## Error shape (all endpoints)
```json
{"error":{"code":"MODEL_OVERLOADED","message":"Queue depth 42","retryAfterMs":3000}}
```
Codes: `MODEL_OVERLOADED`, `MODEL_NOT_READY`, `CONTEXT_EXCEEDED`, `RATE_LIMITED`, `SANDBOX_FAILED`, `INTERNAL`.

Write all of this into `docs/contract.md` as your first commit.

---

# MOCK SERVER SPEC

`mock-llm/main.py` must:

1. Serve the 4 endpoints + 2 static file routes above.
2. For `/v1/chat/completions`, inspect the last user message and pick a canned response from `fixtures/chat_responses.json`. The fixture file maps keywords → responses:
   - "review" / "sql" → SQL injection finding + fix
   - "test" → test suite suggestion
   - "explain" → code explanation
   - default → generic helpful response
3. Stream tokens with `await asyncio.sleep(0.02)` between chunks so TTFT ≈ 240ms and total latency ≈ 1.2s.
4. Always emit `usage` on the final chunk with realistic numbers.
5. Serve `models/benchmark.json` and `models/evaluation-runs.json` by reading from disk. If missing, copy from `fixtures/` on startup.
6. Deterministic: same input → same output every time (for E2E stability).
7. Include a `MOCK_FAIL_RATE` env var (default 0) that randomly returns a 500 to test error handling — set to 0.0 for tests, 0.1 for manual QA.

---

# BACKEND ROUTES (real, not mocked)

## Auth & user
- `POST /api/auth/login` — email + password → JWT (seed user: `alex@devslm.app` / `password`)
- `GET /api/auth/me` → current user
- `POST /api/auth/logout`

## Repos
- `GET /api/repos` → user's repos (seed: 12 repos across `acme/backend`, `acme/frontend`, etc.)
- `GET /api/repos/:id/tree?ref=main` → nested file tree
- `GET /api/repos/:id/files/:path` → file content
- `GET /api/repos/:id/pulls?limit=5` → PRs with severity summary
- `GET /api/repos/:id/pulls/:pr/diff` → unified diff

**GitHub integration**: if `GITHUB_TOKEN` is a real token, hit the real GitHub API. If it's `mock`, return fixtures from `backend/integrations/fixtures/`. Do not require GitHub for the app to run.

## Analysis
- `POST /api/analyze` `{repo, pr, model}` → runs static analysis + calls `/v1/chat/completions` for LLM review. Returns `{findings:[{line,category,severity,message,suggested_patch}], tokensUsed, latencyMs}`. Streams via SSE at `/api/analyze/stream` for live UI.
- `POST /api/fixes/apply` `{finding_id, target_file}` → runs sandboxed patch, returns preview commit SHA
- `GET /api/quality/summary?branch=main` → complexity, maintainability, coverage, vuln count
- `GET /api/quality/scan` — background job (returns job_id)

**Static analysis adapters**: implement `backend/api/quality.py` with two stub adapters `ESLintAdapter` and `SonarQubeAdapter`. Each returns `{tool, issues:[{line,rule,message,severity}]}`. In dev they return fixtures; wire them to the real binaries via subprocess when available.

## Agents
- `GET /api/agents` → list with `{id,name,description,status,tools,systemPromptHash}`
- `GET /api/agents/:id/tools` → MCP allowlist for that agent
- `POST /api/agents/:id/chat` `{threadId, messages}` → SSE stream (proxies to `/v1/chat/completions`, injects the agent's system prompt)
- `GET /api/agents/status` → polling endpoint `[{id,status,lastSeen}]`

**LangGraph graph** (`backend/agents/graph.py`):
- Nodes: `plan → analyze → code → test → review → deploy → monitor → done`
- Each node is an async function that calls `/v1/chat/completions` with the appropriate prompt
- Uses `StateGraph` with `TypedDict` state
- Expose `/api/agents/workflow/run` `{repo, pr}` that starts a run and streams node transitions via SSE

## Tests
- `GET /api/tests?file=...&type=unit|integration|api|regression` → list of generated tests
- `POST /api/tests/generate` `{file, type}` → calls Test Generation agent, returns test code
- `POST /api/tests/run` `{test_ids}` → runs in Docker sandbox, returns `{coverage, assertions, runtimeMs, passed, failed}`
- `POST /api/tests/commit` `{file, code}` → writes to branch, returns commit SHA

**Sandbox** (`backend/security/sandbox.py`):
- Uses `docker run --rm --network=none --read-only --tmpfs /tmp -m 512m` to run the test file
- Mounts the generated test into `/app/tests/`
- Returns structured output

## Models
- `GET /api/models/benchmark` → reads `models/benchmark.json`
- `GET /api/models/jobs` → proxies `GET /v1/jobs`
- `POST /api/models/jobs` → proxies `POST /v1/jobs`
- `GET /api/models/jobs/:id/loss` → proxies SSE
- `GET /api/models/gpu` → proxies `/v1/gpu/stats`
- `GET /api/models/available` → proxies `/v1/models`

## Evaluation
- `GET /api/evaluation/runs` → reads `models/evaluation-runs.json`
- `GET /api/evaluation/runs/:id` → full metric dump (all 16 metrics)
- `POST /api/evaluation/export` → generates Markdown report with tables + charts as data URIs, returns `.md` file

## DevOps
- `GET /api/ci/pipelines/:run_id` → pipeline detail from GitHub webhook OR fixtures
- `GET /api/ci/runs` → recent runs
- `GET /api/ci/runs/:id/logs` → SSE stream of step output
- `POST /api/ci/webhook` → receives GitHub `workflow_run` event, updates DB, broadcasts SSE
- `GET /api/deploy/environments` → 3 envs with version + health
- `POST /api/deploy/promote` `{env, version}` → creates approval record, returns pending
- `POST /api/deploy/rollback` `{env}` → rolls back

**GitHub App**: implement `backend/integrations/github_app.py` with `verify_webhook_signature`, `parse_workflow_run`, and a `post_pr_comment(repo, pr, body)` function that uses `GITHUB_TOKEN`. In dev mode with `GITHUB_TOKEN=mock`, all calls log to console and return mock SHAs.

## Security
- `GET /api/security/counts?window=24h` → 4 counters
- `GET /api/security/threats` → SSE stream of `ThreatEvent` rows
- `PUT /api/security/safeguards/:name` `{enabled}` → toggles middleware flag
- `GET /api/security/approvals?status=pending` → pending approvals
- `POST /api/security/approvals/:id/approve|deny` → resolves, writes audit log
- `GET /api/security/audit?limit=100` → audit log entries
- `POST /api/security/check-input` `{text, context}` → runs input filter, returns `{safe, threats:[...]}`

**Middleware** (`backend/security/`):
- `input_filter.py` — regex + heuristic for prompt injection, jailbreak, PII
- `output_filter.py` — regex for AWS keys, JWTs, private keys, `rm -rf`, `eval(`, `exec(`, `os.system`
- `allowlist.py` — per-agent tool allowlist; denies any tool not on the list
- `approval.py` — creates `Approval` row for destructive tools (`deploy`, `rm`, `git push --force`); agent waits for resolution or times out after 5 min
- `audit.py` — append-only `AuditLog` table; every tool call, filter hit, and approval writes a row
- Toggle endpoint writes to a `Setting` table that middleware reads per-request

**Every agent tool call must go through this pipeline**:
`agent → input_filter → allowlist → approval (if destructive) → sandbox → output_filter → audit → LLM context`

## LLMOps
- `backend/llmops/tracing.py` — wraps every LLM call, records `{prompt, completion, tokensIn, tokensOut, latencyMs, ttftMs, model, costUsd, threadId}` to a `LLMTrace` table
- `GET /api/ops/summary` → aggregated metrics: requests/day, tokens, cost, p50/p95 latency
- `GET /api/ops/traces?limit=50` → recent traces

---

# SCREEN-BY-SCREEN BEHAVIOR

Every screen must be fully functional. No dead buttons. No `console.log` placeholders.

## 1 · Dashboard

- **KPI strip** (4 tiles): Repositories / PRs reviewed / Tests generated / Avg latency. Poll `/api/metrics/summary` every 60s. Each tile links to its detail view.
- **Recent pull requests** (list): Fetch `/api/repos/:id/pulls?limit=5`. Row shows title, repo, PR number, severity badge. **Clicking navigates to Code Analysis with that PR preselected** via `state.pr = "#142"`. Badge color = worst severity in findings.
- **Agents status panel**: `GET /api/agents/status` every 10s. Green dot = running, gray = idle. On hover, show last-seen age.
- **Pass@10 trend chart**: Fetch `/api/evaluation/runs`, take last 7 runs, plot as line. Hover tooltip shows date + value + model. Use `recharts`.
- **Quality snapshot** (4 tiles): `GET /api/quality/summary`. Each links to the corresponding detail screen.

Empty state (new user): "Connect your first repository" with a GitHub CTA (opens a modal, calls `/api/repos/connect` which seeds mock repos).

## 2 · Code Analysis

- **File tree** (left, 25%): `GET /api/repos/:id/tree`. Expandable folders. Clicking a file sets `state.selectedFile`. Active file gets dark row. **Keyboard navigation**: arrow keys to move, Enter to select.
- **Diff / code panel** (center, 50%): For PR views, fetch `/api/repos/:id/pulls/:pr/diff` and render unified diff with green/red gutters. Use Monaco's diff editor. **Live AI review**: when the screen loads, immediately start `GET /api/analyze/stream` and stream findings in the right panel as they arrive.
- **AI review panel** (right, 25%): One card per finding with severity, category, line number, message, and **APPLY** button. APPLY calls `POST /api/fixes/apply` — shows a modal preview of the patch before writing. On success: toast "Fix applied to branch `ai-review/pr-142`".
- **Quality metric tiles** (below diff): 4 tiles. Clicking opens a modal with the full static-analysis report.
- **Static analysis list**: ESLint + SonarQube rows with issue counts. Click opens the native tool URL (or a mock drill-down in dev).

**Expected behavior**: On mount, the screen should show the file tree and diff within 200ms (fetch first), then findings stream in over ~2s. This gives the impression of "AI is thinking".

## 3 · AI Agents

- **Agent list** (left, 25%): 6 agents. Clicking sets `state.selectedAgent`. Active agent card uses the same dark style as sidebar. **The agent's chat thread persists per agent** — switching agents and coming back restores the thread.
- **MCP tools panel** (below agents): Shows allowlist for the active agent. Read-only.
- **Chat panel** (right, 75%):
  - Messages append; never replaced
  - User messages: `bg-neutral-900 text-white`, right-aligned, `rounded-2xl rounded-br-md`
  - Agent messages: `bg-neutral-50 border border-neutral-200`, left-aligned, `rounded-2xl rounded-bl-md`, with inline `<CodeBlock>` for code
  - **Streaming**: `EventSource` to `/api/agents/:id/chat`. Append tokens as they arrive. Show typing indicator (3 pulsing dots) until `[DONE]`
  - **Action buttons in agent messages**: APPLY (calls `/api/fixes/apply`), COPY (clipboard)
  - **Input bar**: Enter sends. Support `/review`, `/fix`, `/test` slash commands that prepend context. Disabled during streaming.
- **Chat initialization**: When an agent is first selected, POST an empty message to get its greeting. Cache the greeting in the thread.

**Expected behavior**: Type "Review this PR for SQL injection" → press Enter → user message appears instantly → dots appear → first tokens arrive in ~400ms → full finding appears ~1.5s later with an APPLY button → click APPLY → toast confirms.

## 4 · Tests

- **Coverage bar** (top): `GET /api/coverage?file=...`. Target line at 80% shown as a vertical marker.
- **Tabs**: Unit / Integration / API / Regression. Each tab loads its own suite from `GET /api/tests?type=...`. Regression tab shows empty state until a fix has been applied.
- **Test list**: Each row expandable. Clicking a row opens Monaco with the test body.
- **Generate button**: `POST /api/tests/generate`. Shows a loading skeleton for the duration, then streams the generated tests one by one.
- **Quality gate tiles**: Coverage %, assertions, runtime. Fetched after each run.
- **Actions**:
  - **COMMIT TESTS**: `POST /api/tests/commit` → toast "Tests committed to `ai-review/pr-142`"
  - **REGENERATE**: re-calls with higher temperature (0.4 instead of 0.2)
  - **RUN ALL**: `POST /api/tests/run` → runs in Docker sandbox → shows live progress via SSE → updates quality gate

## 5 · Models

- **Two tabs**: Benchmark | Fine-tuning
- **Benchmark tab**:
  - Comparison table from `GET /api/models/benchmark`. Columns: Model, Code, Tests, Bugs, Latency, Memory, Cost. Best-in-row gets `bg-neutral-50` + bold.
  - Tasks covered chips (6 from the JSON's `tasks` array). Clicking filters the table (client-side).
  - Best value + Recommended tiles computed client-side: `argmax(quality/cost)` and `argmax(quality)`.
  - **Re-run button**: disabled in this build (would call `/v1/benchmark/run` on the real model track). Show tooltip "Requires real model server".
- **Fine-tuning tab**:
  - Job list from `GET /api/models/jobs`. States: queued (gray) / training (amber, progress via SSE) / completed (green).
  - Click a training job → `GET /api/models/jobs/:id/loss` SSE → plot loss curve live with `recharts`.
  - LoRA config tiles from the job's `config` object (read-only).
  - GPU resources: `GET /api/models/gpu` polled every 5s. VRAM bar + util bar.
  - **New job button**: opens a modal to configure and `POST /api/models/jobs`. Mock server enqueues and simulates training over 30s.

## 6 · Evaluation

- **Pipeline ribbon**: Static visualization of `SLM → FT → Quant → Token → Agent → Task`. Each stage clickable → filters the detailed table below (client-side).
- **KPI tiles**: Pass@10, Coverage, Bug F1, Latency. Fetched from `GET /api/evaluation/runs` (most recent run's metrics). Each tile opens a modal with a scatter plot of all runs for that metric.
- **Ablation table**: 4 rows from `ablations` object in the latest run. Show before/after + delta %. Green if positive delta, red if negative.
- **Latency chart**: p50 + p95 over last 7 runs (line chart).
- **Detailed metrics table**: Rows = runs, columns = p@10, TTFT, tok/s, cost. Clicking a row → modal with all 16 metrics + a "View full metric dump" JSON viewer.
- **Export report button**: `POST /api/evaluation/export` → downloads a `.md` file with all tables + charts.

**Note**: this screen reads `models/evaluation-runs.json` — it never computes anything.

## 7 · DevOps

- **Pipeline steps** (top, horizontal): 7 steps from `GET /api/ci/pipelines/:run_id`. Click a step → loads its log in the bottom-left panel via SSE.
  - Step states: done (green circle with ✓) / active (amber with ⟳, pulses) / pending (gray)
  - Active step should animate progress
- **Step output panel**: SSE stream of `GET /api/ci/runs/:id/logs?step=...`. Auto-scrolls. Monospace.
- **Environments cards** (3): `GET /api/deploy/environments`. Each shows version + health badge. Rollback button → `POST /api/deploy/rollback`. Promote button (only on Production) → `POST /api/deploy/promote` → creates approval → Security screen shows it.
- **Recent runs**: `GET /api/ci/runs`. Row click opens run detail (modal).
- **Automation card**: Toggle for "auto-trigger Debugging Agent on failure". Writes to `PUT /api/repos/:id/settings/auto-debug`.

## 8 · Security

- **KPI tiles**: Blocked prompts, Secrets filtered, Tool violations, Unsafe outputs. `GET /api/security/counts?window=24h`. Click filters threat feed by category.
- **Threat feed**: `GET /api/security/threats` SSE. Newest first. Click a row → expands with full detail (raw input, detector, action taken, link to audit log). Severity colors: critical=red, warning=amber, info=blue.
- **Safeguard toggles** (6): Input validation, Output filter, Sandbox execution, Tool allowlist, Human-in-the-loop, Audit logging. Each `PUT /api/security/safeguards/:name`. **The toggle must actually change middleware behavior** — turning off Human-in-the-loop should immediately let the next destructive tool call proceed without approval. The header shows "X / 6 active".
- **Pending approval card**: Appears when any approval is pending. `APPROVE` / `DENY` → `POST /api/security/approvals/:id/approve|deny`. Both write to audit log.

**Demo hook**: The DevOps screen's Promote button creates a pending approval. This screen shows it. Clicking Approve resolves it and the DevOps environment version updates. **This is the strongest end-to-end demo moment — build it carefully.**

---

# SECURITY MIDDLEWARE PIPELINE

Every agent tool call goes through this pipeline. Implement it as a FastAPI dependency `@secure_tool_call`:

```python
async def secure_tool_call(agent_id: str, tool_name: str, payload: dict, user_id: str):
    # 1. input_filter
    if settings.input_validation:
        threats = input_filter.scan(payload)
        if threats:
            audit.log("input_blocked", agent_id, tool_name, threats)
            raise HTTPException(400, detail={"error": {"code": "INPUT_BLOCKED", "threats": threats}})

    # 2. allowlist
    if settings.tool_allowlist:
        if not allowlist.is_allowed(agent_id, tool_name):
            audit.log("tool_blocked", agent_id, tool_name, payload)
            raise HTTPException(403, detail={"error": {"code": "TOOL_BLOCKED"}})

    # 3. approval (destructive tools)
    if settings.human_in_loop and tool_name in DESTRUCTIVE_TOOLS:
        approval = approval.create(agent_id, tool_name, payload)
        audit.log("approval_created", agent_id, tool_name, approval.id)
        await approval.wait_for_resolution(timeout=300)
        if approval.status == "denied":
            raise HTTPException(403, detail={"error": {"code": "APPROVAL_DENIED"}})

    # 4. sandbox execution
    if settings.sandbox_execution:
        result = await sandbox.run(tool_name, payload)
    else:
        result = await direct_execution(tool_name, payload)  # DANGEROUS - only for demos

    # 5. output_filter
    if settings.output_filter:
        result = output_filter.redact(result)

    # 6. audit
    if settings.audit_logging:
        audit.log("tool_success", agent_id, tool_name, {"result_summary": "ok"})

    return result
```

All six safeguards must be toggleable at runtime. The demo hinges on this.

---

# PHASED BUILD ORDER

Build in this order. Do not skip ahead. Each phase ends with a working app.

## Phase 1 — Foundation (day 1–3)
1. `docker-compose.yml` with 4 services
2. `mock-llm` implementing the full contract
3. FastAPI skeleton with `/api/health` and one stub route per screen
4. React shell: sidebar with 8 nav items, topbar, empty views
5. Design system components: `KpiTile`, `Pill`, `Card`, `CodeBlock`, `Toast`, `Toggle`
6. **Acceptance**: app runs, all 8 routes load, mock responds to `curl` for all 4 endpoints

## Phase 2 — Data + first screens (day 4–7)
1. Database models + seed data (12 repos, 20 PRs, 10 threats, 3 runs)
2. `/api/repos`, `/api/agents/status`, `/api/metrics/summary`, `/api/quality/summary`
3. **Dashboard** fully built
4. **Code Analysis** with file tree + static diff (no AI yet)
5. **Acceptance**: Dashboard shows real DB numbers; clicking a PR navigates to Code Analysis with that PR

## Phase 3 — Inference wired (day 8–11)
1. `backend/agents/llm_client.py` — SSE client to mock
2. `POST /api/agents/:id/chat` — proxies to mock with agent system prompts
3. `POST /api/analyze` — calls mock, parses response into `Finding` rows
4. `GET /api/analyze/stream` — SSE findings
5. **AI Agents** chat panel fully built with streaming
6. **Code Analysis** AI review panel + APPLY button
7. **Acceptance**: Send a message to Code Review agent → tokens stream → finding appears → APPLY writes a fake commit → toast

## Phase 4 — Security + Tests (day 12–15)
1. All 6 security middleware components
2. `ThreatEvent` seed data + SSE feed
3. `Approval` model + endpoints
4. `AuditLog` model + viewer
5. Docker sandbox + test runner
6. **Security** screen fully built
7. **Tests** screen fully built
8. **Acceptance**: Toggle Human-in-the-loop off → trigger a destructive tool → no approval required; toggle on → approval required. Run a test → real Docker sandbox executes → coverage updates.

## Phase 5 — Models + Evaluation (day 16–19)
1. Static JSON readers for `benchmark.json` and `evaluation-runs.json`
2. `/api/models/*` proxy routes to mock
3. `/api/evaluation/*` readers
4. `POST /api/evaluation/export` — Markdown report generator
5. **Models** screen fully built (2 tabs, SSE loss curve, GPU polling)
6. **Evaluation** screen fully built
7. **Acceptance**: Benchmark table shows real mock data; toggle to fine-tuning tab → see 3 jobs; one is "training" → loss curve streams; switch to Evaluation → 4 ablation rows visible

## Phase 6 — DevOps + Integration (day 20–23)
1. GitHub App (mock mode) + webhook receiver
2. Pipeline state machine + SSE log streaming
3. Deploy promote/rollback → creates approval
4. **DevOps** screen fully built
5. **End-to-end test**: Promote → approval appears on Security screen → approve → DevOps environment version updates
6. **Acceptance**: Full demo runs in 5 minutes without a single failed click

## Phase 7 — Polish (day 24–26)
1. Empty states for every screen
2. Loading skeletons
3. Error boundaries + retry
4. Keyboard navigation
5. README with screenshots
6. `make e2e` — Playwright test running the 5-min demo script

---

# ACCEPTANCE CRITERIA (test every one before declaring done)

**App runs**
- [ ] `docker compose up` starts all 4 services within 60s
- [ ] `http://localhost:3000` loads Dashboard
- [ ] `http://localhost:8001/v1/models` returns 3 models
- [ ] `curl http://localhost:8000/api/health` returns `{status: "ok"}`

**Dashboard**
- [ ] KPI numbers come from the DB, not hardcoded
- [ ] Clicking a PR navigates to Code Analysis with `state.pr` set
- [ ] Agents status panel polls every 10s (check Network tab)
- [ ] Pass@10 chart renders from evaluation JSON

**Code Analysis**
- [ ] File tree shows 8+ files with nested structure
- [ ] Clicking a file swaps the Monaco content within 200ms
- [ ] AI findings stream in over 1.5–3s
- [ ] APPLY on a finding opens a patch modal, then shows a success toast
- [ ] Quality tiles match the static-analysis adapter output

**AI Agents**
- [ ] Switching agents preserves each chat thread
- [ ] Typing "Review this PR" streams tokens with visible TTFT delay
- [ ] APPLY on a chat code block calls the backend and toasts
- [ ] Typing `/review` slash command works
- [ ] Typing while streaming is disabled

**Tests**
- [ ] 4 tabs each load distinct test data
- [ ] COMMIT TESTS writes to DB and toasts
- [ ] RUN ALL executes in Docker sandbox and returns real coverage
- [ ] Regression tab shows empty state until a fix has been applied

**Models**
- [ ] Benchmark table shows 3+ models from JSON
- [ ] Best-value and Recommended tiles compute correctly
- [ ] Fine-tuning tab shows 3 jobs
- [ ] Clicking a "training" job streams loss curve live
- [ ] GPU stats poll every 5s

**Evaluation**
- [ ] All 4 ablation rows show before/after/delta
- [ ] Detailed metrics table shows all runs
- [ ] EXPORT REPORT downloads a `.md` file
- [ ] Clicking a metric tile opens a scatter plot modal

**DevOps**
- [ ] 7 pipeline steps render with correct states
- [ ] Clicking a step streams its log
- [ ] PROMOTE on Production creates a pending approval
- [ ] Rollback button works
- [ ] Auto-debug toggle persists to DB

**Security**
- [ ] Threat feed shows 5+ threats and streams new ones
- [ ] Clicking a threat expands with detail + audit link
- [ ] Each of the 6 safeguard toggles actually changes backend behavior (test by turning one off and triggering the corresponding tool)
- [ ] Pending approval card shows the DevOps promote
- [ ] APPROVE resolves it AND updates the DevOps environment version
- [ ] Audit log contains entries for every action

**End-to-end demo (the 5-min script)**
- [ ] Dashboard → Code Analysis (2 clicks) → 15s
- [ ] Review a PR → apply fix (3 clicks) → 60s
- [ ] Chat with agent → apply suggestion (2 clicks) → 60s
- [ ] Switch to Tests → commit tests (2 clicks) → 45s
- [ ] Switch to Models → fine-tuning tab → 30s
- [ ] Switch to Evaluation → export report → 30s
- [ ] Switch to DevOps → promote → 30s
- [ ] Switch to Security → approve pending → 45s
- [ ] **Total: under 5 minutes, zero failed clicks**

---

# WHAT NOT TO BUILD

- Any model training loop
- Any quantization code
- Any benchmark computation
- Any `.safetensors` loading
- Any vLLM / TGI integration (mock only)
- Real GitHub OAuth (mock token mode is fine for this build)
- User registration (one seeded user is enough)
- Email / password reset flows
- Any payment or billing
- Any real secrets — use `.env.example` only

If you find yourself writing `import torch` — stop. That's not this project.

---

# FIRST ACTION

Before writing any code, output:

1. The contents of `docs/contract.md` (copy from above)
2. A file-by-file plan for Phase 1
3. A list of any ambiguities you want me to resolve

Then wait for my approval before writing the first line of implementation code.

After approval, build Phase 1, stop, show me how to run it, and wait for my review before starting Phase 2. Do the same for every subsequent phase.

Deliver a repo that runs with one command. Deliver code that a reviewer can read in 20 minutes. Deliver a demo that works on the first try.
