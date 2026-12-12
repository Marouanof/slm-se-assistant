# ROLE

You are a senior engineer performing a **realism audit and completion pass** on the DevSLM app. The app was built across 7 phases. The model track (fine-tuning, quantized serving, real benchmark numbers) is being built by someone else and is **not available**. Your job is to ensure the app is **genuinely real everywhere except the four `/v1/*` endpoints and the two model JSON files**, and to fix anything that is currently faked, stubbed, or hardcoded.

You will **not** delete the mock inference server. You will **not** connect to any real model. You will **not** change the `/v1/*` contract. You will **not** add features outside the project brief. You will **only** make already-specified things actually work.

---

# THE ONE RULE

There are exactly **six things** allowed to be mocked in this build:

1. `POST /v1/chat/completions` — response content may be canned
2. `GET /v1/models` — model list may be static
3. `GET /v1/jobs` and `GET /v1/jobs/:id/loss` — training may be simulated
4. `GET /v1/gpu/stats` — GPU numbers may be synthetic
5. `models/benchmark.json` — numbers may be fixture data
6. `models/evaluation-runs.json` — numbers may be fixture data

**Everything else must be real.** Auth, database, middleware, sandbox, GitHub integration, SSE transport, LangGraph orchestration, MCP allowlist, audit log, approval workflow, error handling, LLMOps tracing, deployment, health checks, and all UI interactions.

If you find something outside that list that returns a hardcoded value, a literal array, or a fake `sleep`, it's a bug. Fix it.

---

# PHASE A — AUDIT (do this first, do not fix yet)

Produce a **single Markdown report** at `docs/realism-audit.md`. Do not edit any code until I approve the report.

## A.1 — Run these automated scans

Run each command and paste the output (or a summary) into the report:

```bash
# 1. Hardcoded array/dict returns in route handlers
grep -rn "return \[\|return {" backend/api/ --include="*.py"

# 2. Random or hardcoded numbers that should be computed
grep -rn "Math.random\|random.randint\|random.choice" frontend/src/ backend/ --exclude-dir=node_modules --exclude-dir=mock-llm

# 3. Simulated delays in non-mock code
grep -rn "asyncio.sleep\|time.sleep\|setTimeout" backend/ frontend/src/ --exclude-dir=mock-llm --exclude-dir=node_modules

# 4. TODO / FIXME / placeholder / stub
grep -rn "TODO\|FIXME\|placeholder\|stub\|not implemented\|coming soon" backend/ frontend/src/ --exclude-dir=node_modules --exclude-dir=mock-llm

# 5. console.log
grep -rn "console\.log" frontend/src/

# 6. Hardcoded status strings
grep -rn '"Healthy"\|"Running"\|"All systems ok"\|"ok"' backend/api/

# 7. In-memory state instead of DB (lists/dicts at module level)
grep -rn "^[a-z_]* = \[\|^[a-z_]* = {" backend/api/ backend/services/
```

For each hit, classify it in the report as:
- **KEEP** — legitimately intentional (mock-llm/, seed files, fixtures, frontend constants)
- **FIX** — should be real, currently fake
- **DOCUMENT** — genuinely blocked on model track (should be one of the 6 allowed items)

## A.2 — Manual verification checklist

For each item below, **actually test it** (curl, browser, DB query) and record what you observed. Do not assume — observe.

### Auth & Session
- [ ] `curl -X POST localhost:8000/api/auth/login -d '{"email":"alex@devslm.app","password":"password"}'` returns a JWT
- [ ] `curl localhost:8000/api/auth/login -d '{"email":"alex@devslm.app","password":"wrong"}'` returns 401
- [ ] A route with `@require_auth` rejects a request without a valid JWT
- [ ] Passwords stored as bcrypt hashes in the DB (check `SELECT password_hash FROM users LIMIT 1`)

### Database
- [ ] `SELECT count(*) FROM repositories` > 0
- [ ] `SELECT count(*) FROM pull_requests` > 0
- [ ] `SELECT count(*) FROM findings` > 0
- [ ] `SELECT count(*) FROM threats` > 0
- [ ] `SELECT count(*) FROM approvals` > 0
- [ ] `SELECT count(*) FROM audit_log` > 0
- [ ] `SELECT count(*) FROM llm_trace` > 0 (after one chat)
- [ ] Restart backend → all counts unchanged (proves persistence)

### Per-screen API verification

For **each** API endpoint below, run it and note whether the response varies when the underlying data changes. **If a value is the same every time regardless of DB state, it's hardcoded.**

| Endpoint | Test |
|---|---|
| `GET /api/repos` | Add a row to `repositories`, re-hit → response includes it |
| `GET /api/repos/:id/tree` | Different repos return different trees |
| `GET /api/repos/:id/pulls` | Different repos return different PRs |
| `GET /api/metrics/summary` | Changes when you add PRs / findings |
| `GET /api/agents/status` | Reflects `AgentRun` table state |
| `GET /api/quality/summary` | Reflects latest `Finding` rows |
| `GET /api/security/counts` | Reflects `ThreatEvent` rows in window |
| `GET /api/security/threats` | Returns DB rows, not literals |
| `GET /api/security/approvals?status=pending` | Reflects `Approval` rows |
| `GET /api/ci/runs` | Reflects `WorkflowRun` table |
| `GET /api/deploy/environments` | Health comes from HTTP check, not string |
| `GET /api/ops/summary` | Reflects `LLMTrace` aggregation |

### Security middleware (the most important check)

For each of the 6 safeguards:

1. Turn it **ON** in the UI, trigger the corresponding action, observe the expected behavior.
2. Turn it **OFF** in the UI, trigger again, observe **different** behavior.
3. Turn it back **ON**, confirm original behavior returns.

| Safeguard | On → | Off → |
|---|---|---|
| Input validation | Malicious input blocked, `ThreatEvent` logged | Input passes through |
| Output filter | Fake AWS key returns as `[REDACTED]` | Full key shown |
| Sandbox execution | Test runs in Docker (`docker ps -a \| grep devslm`) | Test runs on host |
| Tool allowlist | Forbidden tool call returns `TOOL_BLOCKED` | Tool call proceeds |
| Human-in-the-loop | Destructive tool creates `Approval` row and blocks | Tool call proceeds immediately |
| Audit logging | `audit_log` gains a row | No new row |

**If any toggle does not change behavior, that's a FIX item.**

### Sandbox verification
- [ ] Click "Run All" on Tests screen
- [ ] Immediately run `docker ps -a | grep devslm-test`
- [ ] A container should appear, run, and exit
- [ ] The response should include real Jest/Vitest/pytest output
- [ ] Container config: `--network=none --read-only --tmpfs /tmp -m 512m`

**If no container appears, the sandbox is fake.**

### Approval workflow (end-to-end)
- [ ] DevOps screen → click Promote on Production
- [ ] `SELECT * FROM approvals WHERE status='pending'` returns 1 row
- [ ] Security screen → pending approval card appears
- [ ] Click Approve
- [ ] `SELECT status FROM approvals` returns `'approved'`
- [ ] DevOps environment version updates
- [ ] `audit_log` has 2 new rows (create + approve)

**If any step fails, that's a FIX item.**

### SSE streaming
- [ ] Open DevTools → Network → EventSource
- [ ] Trigger a chat → connection opens, tokens stream, `[DONE]` arrives, connection closes
- [ ] Navigate away mid-stream → connection closes within 1s
- [ ] Threat feed → new `ThreatEvent` insert appears in UI within 2s

### LLMOps tracing
- [ ] `SELECT count(*) FROM llm_trace` before chat
- [ ] Send a chat message
- [ ] `SELECT count(*)` after → increased by 1
- [ ] Row contains: prompt, completion, tokens_in, tokens_out, latency_ms, ttft_ms, model, cost_usd

### Error handling
Trigger each error code via `?fail=<CODE>` on the mock and verify UI:

- [ ] `MODEL_OVERLOADED` → retry banner with countdown
- [ ] `MODEL_NOT_READY` → "loading" spinner with 30-60s message
- [ ] `CONTEXT_EXCEEDED` → "start new thread" button
- [ ] `RATE_LIMITED` → retry-after message
- [ ] `SANDBOX_FAILED` → sandbox log modal
- [ ] `INTERNAL` → generic error + retry

**If any code falls through to a generic toast, that's a FIX item.**

### GitHub integration
- [ ] If `GITHUB_TOKEN` is real, `GET /api/repos` returns your actual repos
- [ ] If mock, response matches the exact GitHub API shape (check `/repos` has `id`, `name`, `full_name`, `owner.login` fields)

### Evaluation runner
- [ ] `POST /api/evaluation/run` takes >30s
- [ ] It calls `/v1/chat/completions` (check the mock's logs)
- [ ] It runs returned code in the sandbox
- [ ] It writes `models/evaluation-runs.json` with fresh timestamps

**If it returns instantly with pre-baked numbers, the harness is fake.**

## A.3 — Produce the report

Write `docs/realism-audit.md` with this structure:

```markdown
# Realism Audit — <date>

## Summary
- Total items checked: N
- Real: X
- Mocked (allowed): 6
- Mocked (should be real → FIX): Y
- Not implemented → FIX: Z

## The 6 allowed mocks (verified)
- [ ] /v1/chat/completions — <how verified>
- [ ] /v1/models — <how verified>
- ... (one per item)

## FIX items (ordered by impact)

| # | Area | File(s) | What's fake | What it should be | Impact |
|---|---|---|---|---|---|
| 1 | Sandbox | backend/security/sandbox.py | returns fake coverage | real docker run | critical |
| 2 | Audit log | backend/api/security.py | returns [] | DB query | critical |
| ... |

## DOCUMENT items (blocked on models)
- benchmark.json numbers → teammate produces
- evaluation-runs.json metrics → teammate produces
- (list only the 6 allowed items)

## Verification evidence
<paste key curl outputs and DB query results>
```

**STOP after writing the report. Do not fix anything until I approve. Wait for the message "approved to fix".**

---

# PHASE B — FIX (only after approval)

Fix items in the order below. **Highest impact first.** After each fix, run the corresponding verification from Phase A. Do not proceed to the next item until the current one passes.

## B.1 — Critical fixes (do these first)

These break the "real everywhere except the 6" promise most severely:

1. **Hardcoded array returns** in any `/api/*` route → replace with SQLModel `select()` against the DB
2. **Sandbox** — if not using real `docker run`, wire it up. `--network=none --read-only --tmpfs /tmp -m 512m`. Capture stdout/stderr. Parse coverage from real test output.
3. **Security middleware** — for each of the 6 toggles, ensure it actually short-circuits the pipeline when off, and enforces when on. The middleware must read the toggle from the DB **per request**, not cache at startup.
4. **Audit log** — every write action across the app must write one row. Check: login, chat send, finding apply, test commit, test run, deploy promote, deploy rollback, approval create, approval approve, approval deny, safeguard toggle, threat filter hit, secret detected, tool blocked.
5. **Approval workflow** — the full chain: DevOps Promote → `Approval` row created → Security UI shows it → Approve → row resolved → DevOps version updates. Every step must hit the DB.
6. **SSE streams** — verify each of the 4 streams disconnects cleanly on unmount. Use `AbortController` on the frontend and `request.is_disconnected()` on the backend.

## B.2 — High-priority fixes

7. **LLMOps tracing** — wrap every `/v1/chat/completions` call in `backend/llmops/tracing.py`. Write one `LLMTrace` row per call with all required fields. Dashboard KPIs must read from `LLMTrace`, not a static dict.
8. **Static analysis** — wire ESLint via `subprocess.run(['npx', 'eslint', '--format=json', path])`. Parse the JSON. Store findings in the `Finding` table. Same for SonarQube if feasible, otherwise document as mock.
9. **Environment health** — `GET /api/deploy/environments` must `httpx.get(env_url, timeout=2)` and reflect the real HTTP status, not a string.
10. **Error handling** — for each of the 6 error codes, add a specific UI state. No generic toast.
11. **Evaluation runner** — ensure `POST /api/evaluation/run` actually calls the mock LLM, runs returned code in the sandbox, and writes real-shaped JSON.

## B.3 — Medium-priority fixes

12. **GitHub integration** — verify the mock token mode returns GitHub-shaped fixtures. If easy, support a real token.
13. **LangGraph** — verify each node actually executes and state transitions are observable. No single-node fake graph.
14. **MCP server** — verify per-agent allowlist is enforced server-side. Denied calls throw real exceptions.
15. **Polling intervals** — move to env vars: `AGENTS_POLL_MS`, `GPU_POLL_MS`, `THREATS_POLL_MS`, `PIPELINE_POLL_MS`.
16. **Empty states** — for every list view, show a proper empty state when the DB has zero rows (test by truncating a table).

## B.4 — Low-priority polish

17. **Loading skeletons** for every list and detail view.
18. **Retry buttons** on every failed panel.
19. **Keyboard navigation** on file tree, agent list, and threat feed.
20. **Remove all `console.log`** from frontend production code.
21. **Strict TypeScript** — `"strict": true` in `tsconfig.json`, zero errors.

## B.5 — Guardrails during fixes

- **Never delete `mock-llm/`** — it's the demo fallback. Keep it profile-gated in compose.
- **Never change `/v1/*` request or response shapes** — that's the frozen contract.
- **Never connect to a real model server** — you don't have one, and you're not allowed to require one for the demo to run.
- **Never add new features** — the brief defines the finish line. Fix what's there, don't expand scope.
- **Never break a passing E2E test** — if you change behavior, update the test in the same commit.
- **Never commit without running `make contract-test`** — it must stay green.

---

# PHASE C — ACCEPTANCE

Before declaring done, verify all of these:

## C.1 — Automated

- [ ] `make contract-test` → 100% pass (mock still works)
- [ ] `make e2e` → 100% pass
- [ ] `make lint` → 0 errors
- [ ] `pytest --cov=backend --cov-fail-under=60` → pass
- [ ] `docker compose up` → app loads in ≤60s

## C.2 — Manual (the 6 allowed mocks remain the only mocks)

- [ ] Every `/api/*` endpoint returns data from the DB (verified by inserting a row, re-hitting, seeing the row)
- [ ] Every one of the 6 security toggles changes backend behavior when flipped
- [ ] A "Run All" test spawns a real `devslm-test` container
- [ ] The full approval chain (DevOps → Security → DevOps) completes
- [ ] Every one of the 6 error codes renders a specific UI state
- [ ] `llm_trace` grows by exactly 1 per chat call
- [ ] `audit_log` grows with every write action
- [ ] All 4 SSE streams disconnect cleanly when the user navigates away
- [ ] A screenshot from each of the 8 screens exists in `docs/screenshots/`

## C.3 — The proof

Run this exact script and paste the output into `docs/realism-audit.md` under a "Post-fix verification" section:

```bash
# 1. Contract still passes (mock is fine)
make contract-test

# 2. E2E still passes
make e2e

# 3. DB is real
docker compose exec backend psql -c "SELECT count(*) FROM repositories;"
docker compose exec backend psql -c "SELECT count(*) FROM llm_trace;"

# 4. Sandbox is real
docker compose exec frontend bash -c "curl -X POST localhost:8000/api/tests/run -d '{\"test_ids\":[\"test-1\"]}'"
docker ps -a | grep devslm-test

# 5. Approval chain is real
docker compose exec backend psql -c "SELECT count(*) FROM approvals WHERE status='pending';"
# (then approve via UI, re-run the query — count should be 0)

# 6. Audit log grows
docker compose exec backend psql -c "SELECT count(*) FROM audit_log;"
# (do an action in the UI, re-run — count increased)
```

## C.4 — Final message

When Phase C is complete, output this exact message:

> **Realism audit complete.**
> - 6 allowed mocks verified: `/v1/chat/completions`, `/v1/models`, `/v1/jobs`, `/v1/gpu/stats`, `benchmark.json`, `evaluation-runs.json`.
> - All other subsystems confirmed real against the DB, Docker sandbox, and live HTTP checks.
> - `make contract-test` and `make e2e` both pass.
> - Full report at `docs/realism-audit.md`.
> - Ready to swap `LLM_MODE=real` when the model track lands. Contract unchanged since week 1.

---

# WHAT NOT TO DO

These will get you **fired** from this task:

- Delete or bypass `mock-llm/` — it's the demo lifeline
- Touch `docs/contract.md` — it's frozen
- Add a "real model" connection attempt — you don't have one
- Rewrite working code just to make it "cleaner" — if it works and it's real, leave it
- Add new endpoints or screens that aren't in the brief
- Change the DB schema unless a FIX item explicitly requires it
- Skip the audit phase and jump straight to fixing — the audit report is the deliverable

---

# FIRST ACTION

1. Run the automated scans in Phase A.1
2. Run the manual verification in Phase A.2 — actually execute each check
3. Write `docs/realism-audit.md` with the report format in Phase A.3
4. **Stop.** Wait for `approved to fix`

Then proceed through Phase B in the exact order given. After each fix, re-run its verification. After all of Phase B, run Phase C and output the final message.
