# DevSLM — Demo → Production Remediation Plan

> Status: **analysis complete**, written before any code change.
> Target: remove every demo/mock/placeholder path and make each screen operate on
> the connected GitHub repository, the real Ollama models behind the inference
> gateway, the real Postgres state, and the real Docker sandbox.

---

## 1. Executive summary

The application is structurally sound: FastAPI + SQLModel + Postgres, React/Vite,
LangGraph orchestration, an SSE inference contract, a Docker sandbox, a security
pipeline, and a working inference gateway in front of Ollama. However, the app is
still wired as a *demo*:

- The database is seeded with 12 fake `acme/*` repositories, 20 fake PRs, 10 fake
  threat events, fake agent runs, fake latency traces, 3 fake CI runs, 3 fake
  environments, and a fake coverage value.
- Several screens read static fixture JSON (`benchmark.json`, `evaluation-runs.json`,
  `integrations/fixtures/*`) instead of the connected repository.
- The AI review never sends the diff to the model. It asks the model to “review the
  diff for repo=X pr=Y” without providing the diff, then parses one finding.
- The agent chat has no repository context and cannot read the real repo.
- The Tests screen returns hard-coded test suites, not generated tests.
- The Models screen contains a a full fine-tuning job simulator (jobs, loss curve),
  which must be removed: fine-tuning is out of scope (handled externally in Colab).
- The Evaluation harness carries fake metrics forward from a fixture and never
  computes them.
- DevOps reads seeded CI runs / environments and “promotes” by editing a DB row.
- Security scans are demo middleware events; no repository scan exists.
- The top app bar exposes a hard-coded model selector (`qwen-7b-lora`,
  `phi-3.5-mini`, `qwen-1.5b`) that no longer matches the real model tags.
- The default compose stack still runs `mock-llm`, and real models are an opt-in
  profile. Production must run the real model track by default.

**Currently connected repositories** (verified live with the configured PAT):
`Bzreioh/youtube-video-downloader` (public, Python, default `main`) and
`Bzreioh/movie-app` (private; the PAT cannot read its contents — it returns 403).
The production app must present whatever GitHub returns and surface permission
errors honestly instead of substituting fixtures.

**Real available models** (verified live):
`slm-qwen3-base:q4_k_m`, `slm-qwen15-sft-v3:q4_k_m` via the gateway on `:8002`
and Ollama on `:11434`.

---

## 2. Production architecture decisions

1. **Inference**: the `ollama` + `inference-gateway` services become the default
   track. `mock-llm` is removed from the compose stack and from the repository.
   `LLM_BASE_URL=http://inference-gateway:8001` is the only backend inference URL.
   The gateway’s `?fail=` hook remains only as a contract-test hook.
2. **Models**: the app manages/uses *available* models only. Fine-tuning, jobs,
   loss curves, and LoRA configuration are removed from the API, gateway, DB, and
   UI. `/api/models` reports the real `/v1/models` list plus real GPU/CPU telemetry.
3. **Repository data**: all repo/PR/tree/file/diff/test/CI/security data comes from
   the live GitHub REST API through `integrations/github_app.py`. No fixtures.
4. **Seeding**: startup seeds only the admin login user (from env) and the six
   safeguard flags. No repositories, PRs, threats, traces, CI runs, environments,
   coverage, or evaluation runs are seeded. The DB volume is reset as part of the
   rollout to purge existing demo rows.
5. **AI review**: the backend fetches the real PR diff (or the selected file at a
   ref), sends it to the real model, requests a strict JSON finding array, parses
   multiple findings, persists them, and streams them. “Apply” posts a real GitHub
   PR review suggestion/comment and marks the finding applied.
6. **Agent**: chat receives the active repo, resolves file paths mentioned in the
   prompt, fetches their real content from GitHub, and includes it as context.
   Every chat/workflow writes a real `AgentRun` row so the status panel is live.
7. **Tests**: generation uses the real file content and the real model; generated
   suites are persisted in a DB table; execution runs in the sandbox against a
   payload containing the real repository files; commit writes the test file to a
   real GitHub branch.
8. **Evaluation**: every metric is measured from real model inference + sandbox
   execution + real hardware telemetry. Metrics that require a labelled dataset
   (bug precision/recall/F1, vuln detection, hallucination rate) are omitted rather
   than fabricated. Ablations are omitted (they require controlled experiments).
9. **DevOps**: CI runs/steps/logs are read from GitHub Actions for the active repo
   and mirrored into `WorkflowRun`; the webhook remains. Promotion/rollback creates
   real GitHub deployments (after human approval) or returns an explicit integration
   error — never a fake success. Environment health is a real HTTP probe against
   URLs configured in env.
10. **Security**: threat counts/feed come only from runtime events. A new repository
    scan fetches real repo files, runs secret + dangerous-pattern detectors, and
    persists findings. Static analysis in Code Analysis scans the selected real
    file instead of the backend container’s current directory.

---

## 3. Complete issue inventory

### 3.1 Cross-cutting / infrastructure

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| INF-1 | Demo seeding on every boot | `backend/db/seed.py` seeds 12 repos, 20 PRs, 10 threats, 3 runs, traces, CI runs, envs, coverage | Seed only admin user + safeguard flags | critical |
| INF-2 | Mock inference is the default stack | `docker-compose.yml` backend depends on `mock-llm`; `.env` points at gateway but the gateway is behind `profiles: [models]` | Make Ollama + gateway default, remove mock-llm | critical |
| INF-3 | Mock inference code shipped | `mock-llm/` implements the whole `/v1/*` surface | Delete mock-llm; keep contract tests pointed at the gateway | high |
| INF-4 | Demo credentials | `alex@devslm.app / password`; no env config | Admin user seeded from `ADMIN_EMAIL`/`ADMIN_PASSWORD` | high |
| INF-5 | Webhook signature uses the PAT | `verify_webhook_signature` keys HMAC with `GITHUB_TOKEN` | Add `GITHUB_WEBHOOK_SECRET`; use it | high |
| INF-6 | Demo fixtures referenced by production code | `integrations/fixtures/*`, `models/benchmark.json`, `models/evaluation-runs.json`, `mock-llm/fixtures/*` | Remove from production paths; delete the fixture files | high |
| INF-7 | Static model selector in the top bar | `Topbar.tsx` hard-codes three demo models | Remove the selector | high |
| INF-8 | Stale model identifiers | `qwen-7b-lora` default in analyze/agents/evaluation; gateway aliases hide it | Single `DEFAULT_MODEL` setting = real tag | medium |
| INF-9 | Shell status says “Mock inference” | `Sidebar.tsx` | Show real inference status | medium |
| INF-10 | Makefile targets reference the mock | `mock-check`, `contract-test` against `:8001`, `models-up` | Retarget to gateway; remove mock targets | medium |

### 3.2 Dashboard

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| DASH-1 | Model selector in the top app bar | `Topbar.tsx:48-58` | Remove it | critical |
| DASH-2 | Demo repos/PRs/metrics | `db/seed.py`; metrics count seeded rows | Compute from real synced GitHub data | critical |
| DASH-3 | Tests-generated KPI seeded | `RUNS` seeds `tests_generated` | Increment from real test generation | high |
| DASH-4 | Pass@10 trend from fixture | `models/evaluation-runs.json` | Real evaluation runs only; empty state otherwise | high |
| DASH-5 | Quality snapshot from demo coverage | `coverage::src/api/users.py = 0.87` | Real sandbox-measured coverage on a real repo file | high |
| DASH-6 | “Connect GitHub” seeds sample repos | `POST /api/repos/connect` → `seed_all()` | Sync real repos from GitHub | critical |
| DASH-7 | Modal promises sample data / mentions `GITHUB_TOKEN=mock` | `Dashboard.tsx:251-255` | Reword to the real import; show real errors | medium |
| DASH-8 | Agents panel always shows seeded runs | `AgentRun` seeds | Real runs written by chat/workflow; idle when none | medium |

### 3.3 Code Analysis

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| AN-1 | **AI review never sends the diff** | `_review()` only sends “Review the diff for repo=… pr=…” | Fetch real PR diff/file content and include it in the prompt | critical |
| AN-2 | Hard-coded demo repo/PR/model | `analyze_stream(repo="acme/backend", pr=142)`, `DEFAULT_MODEL` | Accept repo/pr/file/ref/model; no demo defaults | critical |
| AN-3 | Start AI Review does not pass the repo | `CodeAnalysis.tsx` URL only has `pr` | Send `repo` + `pr` or `repo` + `file` | critical |
| AN-4 | Parser returns exactly one finding and can invent `src/api/users.py` | `parse_findings` / `DEFAULT_PATH` | Structured JSON parsing, multiple findings, real path only | high |
| AN-5 | “Apply” only hashes a string; nothing reaches GitHub | `sandbox.apply_patch` + `/api/fixes/apply` | Post a real PR review suggestion/comment; mark applied | critical |
| AN-6 | Static analysis scans backend CWD, not the repo | `quality.py` runs eslint on `"."` | Scan real repo file content via GitHub | critical |
| AN-7 | Quality scan uses demo branch/coverage | `summary(branch="main")`, `DEFAULT_FILE` | Use repo/branch/file params; real coverage only | high |
| AN-8 | File/diff fallback points at demo files | `_normalize_path`, fixtures | Use real tree/diff paths | high |
| AN-9 | No review possible when a repo has no PRs | PR-only pipeline; connected repo has zero PRs | Add file-review mode | high |

### 3.4 AI Agents

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| AG-1 | No repository context | `api/agents.py` sends only the chat history | Pass active repo; fetch mentioned files; prepend context | critical |
| AG-2 | Frontend does not send the repo | `Agents.tsx` stream body lacks repo | Send `activeRepo` | high |
| AG-3 | Apply button targets a demo file / “latest” finding | `DEFAULT_TARGET = "src/api/users.py"` | Remove/replace with a real action | critical |
| AG-4 | Agent status never updates on real work | only seeded `AgentRun` rows | Write/update AgentRun on chat + workflow | high |
| AG-5 | Default model is stale | `ChatBody.model="qwen-7b-lora"` | Use real `DEFAULT_MODEL` | medium |

### 3.5 Tests

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| TS-1 | Hard-coded suites are returned as “generated tests” | `_suite()` in `api/tests.py` | Generate real tests via model; persist in DB | critical |
| TS-2 | Generate ignores the model output except one attached string | `generate()` | Parse generated code into test cases | critical |
| TS-3 | Runs the demo suites, not generated tests | `_run_and_measure` reads `_suite` | Run the persisted generated tests | critical |
| TS-4 | Sandbox target is a built-in `/users` app, not the repo | `sandbox/app.py` + entrypoint | Execute against real repo files passed in | critical |
| TS-5 | Hard-coded file `src/api/users.py` | `Tests.tsx` and backend default | Real repo file picker | high |
| TS-6 | Commit just hashes code; nothing is committed | `/api/tests/commit` | Commit the real test file to GitHub | critical |
| TS-7 | Coverage seeded/fixture-backed | `db/seed.py` baseline 0.87 | Only sandbox-measured, per repo+file | high |
| TS-8 | In-memory `SUITES` dict | `api/tests.py` | DB persistence | medium |

### 3.6 Models

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| MD-1 | Fine-tuning UI | `Models.tsx` “finetune” tab, jobs, loss curve, LoRA form | Remove entirely | critical |
| MD-2 | Fine-tuning API | `/api/models/jobs*`, `/v1/jobs*` in gateway | Remove routes | critical |
| MD-3 | Demo benchmark file | `models/benchmark.json` with 2 fake models | Replace with real available models + real eval metrics | critical |
| MD-4 | GPU card has no data when jobs tab removed | GPU route real, UI only in finetune tab | Move real telemetry to the Models page | medium |
| MD-5 | Model list mismatch | `/v1/models` returns real tags; UI hard-codes demo names | Use `/api/models` real response | high |

### 3.7 Evaluation

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| EV-1 | Runs read from a fixture file | `models/evaluation-runs.json` | Empty by default; only real runs written | critical |
| EV-2 | Fake metrics carried forward | `CARRIED = [bugPrecision, … , energyWh]` | Remove; compute or omit | critical |
| EV-3 | Ablations are fixture data | `ablations` in the fixture | Remove fixture ablations; new runs have none | high |
| EV-4 | Export crashes with zero runs | `latest = runs_data[0]` | Handle empty state | high |
| EV-5 | Default model stale | `RunBody.model="qwen-7b-lora"` | Real model tag | medium |
| EV-6 | Evaluation not tied to the repo | generic prompt | Use real repo file content as instances | high |
| EV-7 | UI crashes on missing metrics/ablations | `latest.metrics[...]`, `Object.entries(latest.ablations)` | Guard missing values; show “—” | high |

### 3.8 DevOps

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| DO-1 | Seeded CI runs and step logs | `db/seed.py` `CI_RUNS` / `CI_STEP_LOGS` | Read real GitHub Actions runs + jobs + logs | critical |
| DO-2 | Seeded environments point at mock-llm | `ENVIRONMENTS` | Configurable real URLs via env; real HTTP probes | critical |
| DO-3 | Promote/rollback only mutate a DB row | `deploy.py` | Real GitHub deployment after approval; explicit error if unavailable | critical |
| DO-4 | DevOps screen hard-codes `run-9021` and repo `repos[0]` | `DevOps.tsx` | Select real active repo; real run ids; empty state | high |
| DO-5 | Step logs stream seeded lines | `CI_STEP_LOGS` | Stream real job logs (or an explicit unavailable message) | high |
| DO-6 | WorkflowRun has no repo association | table lacks `repo` | Add `repo`; filter per repo | high |

### 3.9 Security

| ID | Issue | Evidence | Required fix | Severity |
|---|---|---|---|---|
| SE-1 | 10 seeded threats | `db/seed.py` `THREATS` | Remove; runtime events only | critical |
| SE-2 | Counts inflated by seeds | security counts | Real events only | high |
| SE-3 | No repository security scan | Security screen has no scan | Add real repo secret/dangerous-pattern scan | critical |
| SE-4 | “Reports” are demo middleware events | threat feed | Show real scan findings + runtime threats | high |
| SE-5 | Scan results not tied to a repo | n/a | Persist repo/path on findings | high |
| SE-6 | Security page cannot select a repo | n/a | Use active repo; show scan action/results | medium |

---

## 4. Required schema changes

A DB reset is part of the rollout (the current volume contains demo rows), so
`SQLModel.metadata.create_all` is sufficient; no live migration is required.

- `Finding`: add `repo: str = ""` so file-mode and repository-scan findings are
  attributable without a PR.
- `GeneratedSuite` (new): `id`, `repo`, `path`, `type`, `tests` (JSON),
  `created_at`, `updated_at`.
- `WorkflowRun`: add `repo: str = ""`.
- `Environment`: keep; seed from env URLs, version starts empty.

---

## 5. API changes (contract for the frontend)

| Method | Path | Change |
|---|---|---|
| GET | `/api/repos` | Always live GitHub; no fixture mode |
| POST | `/api/repos/connect` | Live sync (no seeding) |
| GET | `/api/repos/{id}/tree` | Live GitHub (unchanged surface) |
| GET | `/api/repos/{id}/files/{path}` | Live GitHub (unchanged) |
| GET | `/api/repos/{id}/pulls` | Live GitHub (unchanged) |
| GET | `/api/analyze/stream` | New query params: `repo`, `pr`, `file`, `ref`, `model` |
| POST | `/api/analyze` | New body: `repo`, `pr`, `file`, `ref`, `model` |
| POST | `/api/fixes/apply` | Real GitHub PR suggestion/comment |
| POST | `/api/agents/{id}/chat` | Adds `repo`; real repo context; writes AgentRun |
| GET | `/api/agents/status` | Real AgentRun state |
| GET | `/api/models` | New: real available models + latest real eval metrics |
| GET | `/api/models/gpu` | Real gateway telemetry (kept) |
| DELETE | `/api/models/benchmark`, `/api/models/jobs*` | Removed |
| GET | `/api/tests` | Requires `repo`, `path`, `type`; returns persisted suite |
| POST | `/api/tests/generate` | Requires `repo`, `path`, `type`; real model + file content |
| POST | `/api/tests/run` | Runs persisted tests against real repo files |
| POST | `/api/tests/commit` | Real GitHub branch commit |
| GET | `/api/coverage` | Requires `repo`, `path`; real measured only |
| GET | `/api/evaluation/runs` | Real runs only (possibly empty) |
| POST | `/api/evaluation/run` | Real model + sandbox + repo context; no carried metrics |
| POST | `/api/evaluation/export` | Handles empty state |
| GET | `/api/ci/runs?repo=` | Live GitHub Actions sync + DB mirror |
| GET | `/api/ci/pipelines/{id}?repo=` | Real jobs → steps |
| GET | `/api/ci/runs/{id}/logs?repo=&step=` | Real job logs |
| POST | `/api/deploy/promote` | Body adds `repo`; real deployment after approval |
| POST | `/api/deploy/rollback` | Body adds `repo`; real deployment |
| GET | `/api/deploy/environments` | Real configured URLs |
| POST | `/api/security/scan` | New: real repository scan |
| GET | `/api/security/findings?repo=` | New: scan results |

---

## 6. Frontend changes

- `Topbar`: remove the model selector; keep repo selector + safeguards + theme.
- `Sidebar`: real inference status (online/offline) instead of “Mock inference”.
- `store`: no demo repo/model defaults.
- `Dashboard`: real KPIs, PRs, agent status, trend, quality; real import CTA.
- `CodeAnalysis`: pass repo throughout; enable file-review mode; real static/quality
  scan; apply = real PR suggestion; remove demo path copy.
- `Agents`: send repo; remove demo Apply; show real activity.
- `Tests`: real repo/file selector; real generated suites; real run/commit; real
  coverage.
- `Models`: remove fine-tuning tab/jobs/loss/modal; show real available models,
  real telemetry, real evaluation-derived metrics.
- `Evaluation`: real runs; guard empty/missing metrics; remove ablation fixture
  assumptions; pass repo to the harness.
- `DevOps`: active repo; real runs/logs; empty states; promote/rollback with repo.
- `Security`: active repo; repository scan button + results; real counts/feed.

---

## 7. Removal list (demo artifacts)

- `mock-llm/` (service, fixtures, Dockerfile) — delete from the repo and compose.
- `backend/integrations/fixtures/{tree,files,pulls,diff}.*` — delete.
- `inference-gateway/fixtures/jobs.json` and `/v1/jobs*` routes — delete.
- `models/benchmark.json` — delete.
- `models/evaluation-runs.json` demo content — reset to `{"runs": []}`.
- `db/seed.py` demo constants/rows — delete.
- Fine-tuning types/routes/UI (`Job`, jobs queries, Models finetune tab) — delete.
- Demo `DEFAULT_PATH`, `DEFAULT_FILE`, `DEFAULT_MODEL`, `SUITES` — delete.

---

## 8. Verification plan (must pass before claiming completion)

1. `docker compose down -v && docker compose up -d --build` starts Postgres,
   Ollama, inference gateway, backend, frontend, sandbox image. No mock-llm.
2. `GET /api/repos` returns only the live GitHub repos; DB has no `acme/*` rows.
3. Dashboard KPIs equal DB/GitHub state; no seed rows; model selector absent.
4. `POST /api/analyze` / `/api/analyze/stream` sends a real diff (or file) to
   `slm-qwen3-base:q4_k_m`, returns real findings, persists them.
5. Apply on a PR finding creates a real GitHub review comment/suggestion.
6. Agents chat receives repo context; a mentioned file’s content is present in the
   request; a new `AgentRun` row is written and `/api/agents/status` reflects it.
7. Tests generate from a real file, persist, run in the sandbox, return real
   pass/fail/coverage, and commit to a real branch.
8. Models page shows the two live tags and real telemetry; no fine-tuning UI/API.
9. `POST /api/evaluation/run` writes a run whose metrics are derived from real
   inference + sandbox; no fixture/carry-forward values.
10. DevOps reads live GitHub Actions (or honest empty/error); promote/rollback
    either creates a real GitHub deployment or returns an explicit error.
11. Security scan fetches the real repo and returns real secret/pattern findings;
    threat counts contain no seeded rows.
12. No `mock`, `fixture`, `demo`, `sample`, or fake-metric path remains in a
    production code path (grep audit documented below).
13. Backend tests and frontend typecheck pass. Tests use stubs for GitHub/LLM only
    in unit tests, never in production code.

---

## 9. Known external constraints (documented, not worked around with fake data)

- **PAT scope**: the configured fine-grained PAT can list repos and read
  `Bzreioh/youtube-video-downloader`, but returns 403 for `Bzreioh/movie-app`
  contents and for PR listing on that private repo. The app will show the real
  GitHub error; the token must be widened for full access.
- **No PRs / Actions** exist on the connected public repo today. PR review and CI
  views therefore show honest empty states until such data exists. File-review mode
  makes Code Analysis usable without a PR.
- **Deployments**: promotion requires a GitHub token with deployments permission
  and (optionally) configured environment URLs. Without it the API returns a clear
  integration error; it never fakes a deployment.
- **Sandbox dependencies**: generated tests run in the locked-down sandbox image.
  A repository file that imports libraries not present in the image will produce a
  real collection/import failure; that result is reported, not hidden.
- **No model fine-tuning**: removed by requirement; fine-tuning is external.

---

## 10. Rollout order

1. Compose/env: real model track default; remove mock-llm; new settings.
2. DB models + seed: purge demo data; add `repo`/`GeneratedSuite` fields.
3. GitHub integration: real only; add Actions/deployments/commit/comment helpers.
4. Backend APIs: repos, analyze, agents, tests, models, evaluation, ci, deploy,
   security.
5. Frontend screens: Topbar/store/Dashboard/Code/Agents/Tests/Models/Eval/DevOps/
   Security.
6. Delete demo artifacts.
7. Reset volumes, rebuild, run the verification plan.
