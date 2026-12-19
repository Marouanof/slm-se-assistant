# DevSLM — Full App Audit & Test TODO

**Objective.** Systematically exercise every page, feature, action and workflow in the
running DevSLM app against *live* integrations, record what works / is broken / is missing,
replace empty sections with real data, and implement **persistent history** for AI reviews,
scans and deployments so results can be revisited without re-running.

**Ground rules (from the request).**
- No mock data, no simulated "success". Every result must come from the running app and live integrations.
- Fix issues as they are found; log progress here.
- Anything unverifiable (e.g. an external outage) is reported as *unavailable*, never as a fake pass.

Legend: `[ ]` todo · `[~]` in progress · `[x]` done · `[!]` broken · `[~]` partial · `[-]` n/a

**Method.** Black-box probes of the live stack (`localhost:8000` API, `:3000` UI) with the real
admin login and the live `GITHUB_TOKEN` (user `Bzreioh`), plus source review to confirm wiring.

**Environment facts (verified this session).**
- 5 containers up: frontend, backend, inference-gateway, postgres, ollama.
- Live GitHub is reachable with a real 40-char token; `/api/repos` returns 4 real repos:
  `Bzreioh/devslm-e2e-vuln-demo`, `Bzreioh/devslm-e2e-site-demo`, `Bzreioh/youtube-video-downloader`, +1.
- **Container DNS to external hosts is intermittent** (`Temporary failure in name resolution`), so
  every GitHub-backed call is flaky → the app must degrade gracefully instead of hanging/500-ing.

---

## A. Cross-cutting findings (highest impact)

- [x] **A1 — `GET /api/repos` has no DB fallback.** Fixed: `_sync_live_repos(session, tolerate_outage=True)`
  serves cached `Repository` rows when GitHub is unreachable; transport errors map to a clean `503`.
- [x] **A2 — `github_error()` only maps `HTTPStatusError`.** Fixed: `httpx.TransportError` → `503 GITHUB_UNREACHABLE`
  (`api/common.py` and `api/repos.py::_github_error`).
- [x] **A3 — No persistent history for AI reviews, scans, or deployments.** Fixed: added `ReviewRun`,
  `ScanRun`, `DeploymentRecord` tables + persistence on every real run + history endpoints + UI panels (section D).
- [ ] **A4 — Empty production sections.** `/api/ops/trajectories` `[]`, `/api/deploy/environments` all
  `health: unknown`, `/api/security/approvals` `[]`, `prsReviewed: 0`, threat feed empty. Must be
  populated by running the real flows, not seeded mocks.

## B. Page-by-page audit

### B1. Login (`/login`)
- [x] Live login works (`admin@devslm.local` → real JWT). Wrong password rejected.
- [ ] Verify logout, token expiry, and the change-password action.

### B2. Dashboard (`/dashboard`) — `GET /api/metrics/summary`
- [x] Loads live: `repositories: 4`, `prsTracked: 3`, `prsReviewed: 0`, `threatsBlocked: 0`.
- [!] `prsReviewed` is 0 — no review has ever been persisted end-to-end (feeds A3/A4).

### B3. Code Analysis (`/code`) — `/api/repos`, `/api/analyze`, `/api/analyze/stream`
- [x] Repos list loads live (flaky, see A1).
- [ ] Run a **real** AI review of a real PR/file on `devslm-e2e-vuln-demo`; confirm findings render and persist.
- [ ] Confirm the review record is stored and re-viewable (A3).

### B4. AI Agents (`/agents`) — `/api/agents`, `/api/agents/status`, `/api/agents/{id}/history`
- [x] 6 agents listed; agent status + history endpoints respond.
- [ ] Trigger a real workflow run and confirm the trajectory + `AgentRun` history persists.

### B5. Tests (`/tests`) — `/api/tests`, `/api/coverage`, `/api/tests/run/stream`
- [!] `/api/tests` returns `400 REPO_AND_PATH_REQUIRED` without params (expected server contract) — verify the UI supplies them and gets real data.
- [ ] Generate + run a real suite on a real repo file; confirm results persist.

### B6. Benchmark (`/benchmark`) — `/api/evaluation/runs`, `/api/evaluation/benchmark`
- [x] Loads live: real Kaggle study metrics + `limitations[]`; evaluation runs `run-0002..0004`.
- [ ] Confirm all charts/tables render from live data (no dead callouts).

### B7. Monitoring (`/monitoring`) — `/api/ops/*`, `/api/models/runtime`
- [x] Runtime profile live (`Q4_K_M`, `numCtx 8192`, greedy).
- [!] Trajectory explorer empty (`/api/ops/trajectories` `[]`) → surfaces A4; populate by running workflows.

### B8. DevOps (`/devops`) — `/api/ci/runs`, `/api/deploy/environments`, `/api/deploy/approvals`
- [!] Environments all `health: unknown`, empty versions → no real deployment has been executed.
- [ ] Execute a real promote + rollback against a real repo and persist a deployment history (A3).

### B9. Security (`/security`) — `/api/security/*`
- [x] `counts`, `audit`, `redteam`, `safeguards`, `approvals`, streamed `threats` respond live.
- [ ] Run a **real** security scan on `devslm-e2e-vuln-demo`; confirm findings come from real file contents
  (not demo data) and persist as a scan record (A3).

### B10. Settings (`/settings`) — `/api/settings/github`, `/api/settings/system`
- [x] GitHub connected (source `env`, login `Bzreioh`, real scopes) — slow when DNS is flaky (A1).
- [ ] Verify connect/disconnect round-trip and the system/inference panel.

## C. Deploy / security / scanning — real scenarios

- [ ] **C1** Run a real code-quality scan and a real security scan against `devslm-e2e-vuln-demo`'s real
  file contents; record actual findings (slugs, paths, severities) here. — **unavailable this run** (no
  outbound internet; `POST /api/security/scan` correctly returns `503 GITHUB_UNREACHABLE`).
- [ ] **C2** Execute a real deployment flow (CI run → approval → promote → rollback) and record actual output.
  — **unavailable this run** (needs GitHub). Code path covered by `test_api_deploy.py`.
- [ ] **C3** Open a **real PR** on a live repo to exercise the PR-based review path end-to-end. —
  **unavailable this run** (needs GitHub).

## D. Persistent history (explicit feature request)

Design — three append-only tables (auto-created by `init_db()`'s `create_all`, no migration needed):

- [x] **D1** `ReviewRun`: repo, pr/ref, path, model, status, findings by severity, tokens, duration_ms, created_at.
- [x] **D2** `ScanRun`: kind (`quality`/`security`), repo, path/ref, files_scanned, findings count + severity split, per-tool breakdown, created_at.
- [x] **D3** `DeploymentRecord`: repo, environment, action (`promote`/`rollback`), ref/version, status, actor, detail, created_at.
- [x] **D4** Persist on every run: `analyze` (POST + stream), `quality/scan`, `security/scan`, `deploy` approve (promote/rollback).
- [x] **D5** History endpoints: `GET /api/reviews`, `/api/reviews/{id}`, `/api/quality/scans`, `/api/security/scans`, `/api/deploy/history`.
- [x] **D6** UI: history panels on Code Analysis (`Review history`), Security (`Scan history`), DevOps (`Deployment history`); Monitoring's trajectory explorer kept.

## E. Verification

- [x] **E1** Backend `pytest` passes — **249 passed** (added tests for the history endpoints/tables + the repos outage fallback).
- [x] **E2** Frontend `tsc --noEmit` + `vite build` pass.
- [~] **E3** Updated source deployed into the running backend via `docker cp` + `docker restart` and every
  endpoint re-probed live (see notes). Full image **rebuild is blocked by a host-wide network outage**
  (below), not by code — the dependency conflict that previously failed the build is fixed (`requirements.txt`).
- [x] **E4** `docker compose build backend` **dependency conflict root-caused and fixed**. `semgrep>=1.90`
  was resolving to the newest **1.190.0**, whose new dep set is mutually unsatisfiable with the pinned set.
  Pinned to the version the working image already ships: `semgrep==1.139.0` (`pip check` → "No broken
  requirements found" against the exact pinned set). After the pin, the rebuild's `pip` step no longer
  reaches `ResolutionImpossible`; it now stops purely at **dependency download** (`Temporary failure in
  name resolution`) — an environmental DNS/egress failure, not a code or dependency issue.

### E3 note — live re-probe (updated source, `devslm-backend-1`)

Deployed with `docker cp backend/. devslm-backend-1:/app/` + `docker restart` (the container's writable
layer keeps the new files; no rebuild required). Results:

| Endpoint | Before | After | Body |
|---|---|---|---|
| `GET /api/repos` | **500** | **200** | 4 cached repos (`Bzreioh/youtube-video-downloader`, `…/movie-app`, …) — outage fallback works |
| `POST /api/security/scan` | hang/500 | **503** | `{"error":{"code":"GITHUB_UNREACHABLE", …}}` — clean, no hang |
| `GET /api/settings/github` | hang | **200** | `connected:true`, `maskedToken: ghp_•••dcbZ`, `login:null` (GitHub unreachable) |
| `GET /api/reviews` | 404 | **200** | `[]` |
| `GET /api/security/scans` | 404 | **200** | `[]` |
| `GET /api/quality/scans` | 404 | **200** | `[]` |
| `GET /api/deploy/history` | 404 | **200** | `[]` |
| `GET /api/metrics/summary` | 200 | **200** | `repos:4, prsTracked:3, prsReviewed:0, testsGenerated:24, avgLatencyMs:76359` |
| `GET /api/deploy/environments` | 200 | **200** | staging/canary empty; `production version:"e2e-test"` (a real past deploy) |
| `GET /api/models/runtime` | 200 | **200** | `available:true`, Q4_K_M, numCtx 8192, greedy |
| `GET /api/settings/system` | 200 | **200** | inference `reachable:true`; github `connected:true (env)` |
| `GET /api/security/safeguards` | 200 | **200** | `active:6/6` |

### E3 note — environment blocker (report as unavailable, not failure)

As of this run the **host has no outbound internet at all** (not just DNS): `curl` to
`api.github.com` / `pypi.org` times out even with hard-coded IPs via `--resolve`, and PyPI connections
time out from a throwaway container. Consequences:

- The image rebuild's `apt` and `pip` steps cannot reach Docker's repo / PyPI → rebuild is environment-blocked.
- The **frontend container** similarly serves a pre-change bundle; its `npm ci` / `vite build` is
  network-blocked too, so the new history panels are not yet visible in the running UI (the bundle builds
  clean locally — E2).
- No live GitHub flow can run (reads, reviews, scans, PRs, deployments) → **B3–B10 and C1–C3 are
  *unavailable* this run**, not "passing". They will be completed the moment egress returns; the code
  paths are already proven by the 249-test suite (SQLite + GitHub stub).

---

## F. Progress log

| When | Item | Result |
|---|---|---|
| audit | A1–A4 | Confirmed via live probes + source review |
| audit | B2, B6, B7, B9, B10 | Endpoints respond live with real data |
| audit | GitHub reachability | Verified: 4 real repos, token = `Bzreioh`; DNS flaky |
| fix | A1, A2 | `tolerate_outage` cache fallback + `TransportError`→`503` in `api/repos.py`, `api/common.py` |
| feat | D1–D5 | `ReviewRun`/`ScanRun`/`DeploymentRecord` + persistence + 5 history endpoints |
| feat | D6 | History panels added to Code Analysis, Security, DevOps |
| test | E1 | `pytest` → **249 passed** (SQLite + GitHub stub, run in the backend container) |
| test | E2 | `tsc --noEmit` clean; `vite build` OK (764 kB bundle) |
| test | E3 | Backend image rebuild attempted; transient registry/network failures (see note) |
| fix | A1/A2 live | `GET /api/repos`: **500 → 200** (cached fallback); `POST /api/security/scan`: **503 `GITHUB_UNREACHABLE`** (no hang) |
| deploy | E3 | New source live in `devslm-backend-1` via `docker cp` + `docker restart`; history endpoints `GET …/reviews|scans|history` → **200 `[]`** |
| fix | E4 | Root-caused pip `ResolutionImpossible`: `semgrep>=1.90`→1.190.0; pinned `semgrep==1.139.0` (matches working image, `pip check` clean) |
| probe | B-series | 14 screens' endpoints re-probed live; all offline-capable ones 200 with real data (metrics, agents, models/runtime, evaluation, deploy/envs, safeguards, audit, settings/system) |
| blocked | C1–C3, B3–B10 | Host has **no outbound internet** this run → GitHub-backed live runs reported **unavailable**, not passed |
