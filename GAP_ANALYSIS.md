# DevSLM — Gap Analysis vs. the Course Brief

**Project:** *Small Language Models for Intelligent Software Engineering, Testing and DevOps*
**App under review:** DevSLM (`/home/ibrahim/Desktop/devslm`)
**Date:** 2026-12-15
**Method:** full code read (`backend/`, `frontend/`, `inference-gateway/`, `docs/`, compose/env) **plus a live run of the stack** (frontend `:3000`, backend `:8000`, inference gateway `:8002`, Ollama `:11434`, Postgres `:5432`). Every "verified" line below was observed against the running system, not assumed.

---

## 0. TL;DR

DevSLM is a **genuinely working, real-data AI software-engineering platform**. The full deliverable flow
(Repository → Code Analysis → AI Review → Test Generation → Automated Testing → Quality Assessment →
DevOps → Monitoring/Audit) is implemented and runs on live GitHub repos + live Qwen SLMs + a real Docker
sandbox. Benchmarking, testing, quality scanning, CI/CD reading and a full security pipeline are real.

However, measured against the brief it is **structurally strong but research-incomplete**. The single
biggest gaps are:

| # | Brief area | Verdict |
|---|---|---|
| 1 | **Ablation studies (base vs FT, FP16 vs INT8/INT4, prompt, context, single vs multi-agent)** | **❌ Missing** — no ablation runner; `ablations` stores per-item dumps, not comparisons. |
| 2 | **Full metric set (pass@k, hallucination rate, GPU/CPU memory, cost/task, energy)** | 🟡 Partial — pass@1 works; **pass@k, hallucination, energy, GPU memory missing**. |
| 3 | **Real MCP integration** | 🟡 Partial — a bespoke `/mcp` HTTP dispatcher, **not the Model Context Protocol**; no MCP SDK/transports/external servers. |
| 4 | **AI assistant wired into CI/CD** | 🟡 Partial — reads Actions + can commit; **no shipped CI workflow runs the assistant**. |
| 5 | **Indirect prompt-injection / supply-chain / autonomy defenses** | 🟡 Partial — good base, but repo content reaches the model **unfiltered**, no supply-chain scan, no autonomy limits. |
| 6 | **LLMOps (prompt/dataset/model version, agent trajectories, eval registry)** | 🟡 Partial — traces exist; registries/trajectories/versioning missing. |

**Decisions already made (not gaps):**
- **Fine-tuning runs externally on Google Colab** — the equipment has no local GPU, so training (Unsloth / QLoRA / PEFT) happens off-app and the app only imports and serves the resulting adapter (`slm-qwen15-sft-v3`). The only open item is documenting the Colab procedure for reproducibility.
- **Phi is out of scope by decision** — benchmarking and serving stay within the Qwen family; model breadth means additional *Qwen* sizes/variants, not Phi.

Plus housekeeping defects found live: **1 failing backend test**, **stale/contradictory docs** (`guide.md`, `docs/contract.md`, `docs/realism-audit.md`, `prompt.md` still describe the removed `mock-llm`), and a **real GitHub PAT committed in `.env`** (should be rotated + git-ignored).

---

## 1. What was tested (live evidence)

Commands run against the already-running compose stack.

```
GET  /api/health                  -> {"status":"ok"}
GET  :8002/v1/models              -> {"models":[{"id":"slm-qwen3-base:q4_k_m","ready":true,"quant":"Q4_K_M","ctx":8192},
                                                   {"id":"slm-qwen15-sft-v3:q4_k_m","ready":true,"quant":"Q4_K_M","ctx":8192}]}
GET  :8002/v1/gpu/stats           -> {"vramUsed":2.0,"vramTotal":5.8,"utilPct":0,"tempC":0.0,"powerW":0.0,...}
POST /api/auth/login              -> JWT issued (157 chars)
GET  /api/repos                   -> 4 real repos (Bzreioh/*), live from GitHub
GET  /api/metrics/summary         -> {repositories:4, prsReviewed:0, prsTracked:3, testsGenerated:24,
                                      avgLatencyMs:80645, threatsBlocked:0}
GET  /api/models                  -> 2 live tags + latest real per-model evaluation
GET  /api/evaluation/runs         -> run-0003/run-0004 (real benchmark runs, dataset="benchmark")
GET  /api/evaluation/benchmark    -> offline Kaggle-T4 study (available:true)
GET  /api/security/counts         -> {blockedPrompts:0,secretsFiltered:0,toolViolations:0,unsafeOutputs:0}
GET  /api/ops/summary             -> {requestsPerDay:9, tokens:9452, costUsd:0.0085, p50:77682ms, p95:231081ms}
GET  /mcp/tools                   -> apply_patch, commit_tests, deploy, list_tree, post_pr_comment,
                                      read_file, read_logs, rollback, run_tests, write_file
```

**Automated tests**

| Check | Result |
|---|---|
| Backend `pytest` (in container) | **190 passed, 1 failed** (`tests/test_api_deploy.py::test_environments_are_configuration_rows`) |
| Frontend `tsc --noEmit` | ✅ clean (0 errors) |
| Live inference latency | ~**80 s/request** average (CPU-only host, `p95 ≈ 231 s`) — a real constraint for demos/benchmarks |

**Why the 1 test fails (real defect):** the test asserts `all(env.health == "unknown")` on the assumption that deploy URLs are empty. The live `.env` sets `DEPLOY_PRODUCTION_URL`, so the endpoint performs a real HTTP probe and returns a non-`unknown` health. The test is **not isolated from environment config** → it should monkeypatch `settings.deploy_*_url`.

---

## 2. Requirements coverage matrix (brief §2–§5)

Legend: ✅ implemented · 🟡 partial · ❌ missing

### §2 Main R&D components

| Brief requirement | Status | Evidence in app | Gap to close |
|---|---|---|---|
| **SLM benchmarking: SLM families; 6 SE tasks** | 🟡 | Live harness `POST /api/evaluation/benchmark/run` scores 6 tasks (code-gen, completion, bug-detect, explain, refactor, test-gen) vs. private refs; offline Kaggle study in `benchmark_summary.json` | Only **2 Qwen tags** (`slm-qwen3-base`, `slm-qwen15-sft-v3`). Phi is **excluded by decision**; adding another Qwen size/variant would still strengthen the baseline-vs-fine-tuned comparison. |
| **Efficient fine-tuning (Unsloth + LoRA/QLoRA/PEFT)** | 🟢 external | `backend/api/models.py` docstring: *"Fine-tuning is intentionally absent: handled outside this application"*; README: *"intentionally out of scope"* | **By design** — the equipment has no GPU, so fine-tuning runs **externally on Google Colab** with Unsloth/QLoRA, and the app only **imports and serves** the resulting adapter (`slm-qwen15-sft-v3` proves the path works). Open item: capture the Colab notebook (dataset, hyperparameters, adapter export) so §2 is reproducible and the base-vs-FT ablation has a documented origin. |
| **Performance optimization: quant 4/8-bit, KV cache, efficient attention, batching, context compression, prompt optimization, token reduction** | 🟡 | Models served as **Q4_K_M**; gateway pins greedy decoding; `ROUTING_MAX_PREDICT` token cap; prompt truncation budgets (`MAX_CONTEXT_CHARS`, `MAX_SOURCE_CHARS`); latency/TTFT/tokens/s surfaced | No **INT8 vs INT4** comparison, no **KV-cache / attention / batching** config or experiment, no **context-compression** or **prompt-optimization** toggles, no **token-reduction** measurements. Memory is a **CPU/RAM approximation** (no GPU). |
| **Software quality: maintainability, complexity, vulnerabilities, coding standards, technical debt, static-analysis tools** | 🟡 | `api/quality.py` — `PythonStaticAdapter` (AST), `SecretPatternAdapter`, stored `Finding`s; dashboard quality tiles | **Python-only**; complexity = branch-count heuristic; maintainability = severity grade; **SonarQube adapter returns `available:false`**; no real linter (ESLint/ruff/mypy/SonarQube) wired; **no technical-debt metric**; multi-language absent. |
| **Automated testing: unit/integration/API; coverage; regression; detect failing tests + propose fixes** | 🟡 | `api/tests.py` generates tests via model, runs in Docker sandbox, measures real coverage, commits to a GitHub branch; `type` ∈ {unit, integration, api, regression} | Types are only a **prompt hint** (no integration/API scaffolding, no live-server fixtures); **regression generation** not distinct; **no "detect failing test → propose fix" loop** (no self-heal). |
| **Agentic SE: LangGraph agents (Code Analysis, Test Gen, Debugging, Documentation, Code Review, DevOps)** | 🟡 | `agents/graph.py` LangGraph graph `plan→analyze→code→test→review→deploy→monitor`; 6-agent registry + chat with per-agent system prompts | Graph is a **fixed linear chain** with no conditional edges, no tool-calling/ReAct loop, no planner branching; agents **don't autonomously invoke tools**; **no single- vs multi-agent ablation**. |
| **MCP integration: controlled access to repos, docs, DBs, issue trackers, testing frameworks, DevOps** | 🟡 | `mcp/server.py` exposes `GET /mcp/tools` + `POST /mcp/call` through the security pipeline; allowlist per agent | **Not the Model Context Protocol** — it is a small custom HTTP dispatcher. No MCP SDK, no stdio/SSE transport, no external MCP servers (GitHub/DB/issue-tracker/test-framework). Repo/DB access bypasses MCP entirely (internal `github_app`). |
| **DevOps/CI-CD: AI assistant in Git/GitHub + CI/CD (review, tests, quality, docs, deploy)** | 🟡 | `api/ci.py` reads live GitHub Actions runs/jobs/logs; `ci_webhook.py` HMAC webhook; real GitHub Deployment objects; commits tests/edits to `devslm/*` branches | **No shipped workflow** (`.github/workflows/*`) that runs the assistant on PRs/pushes; review/tests/quality/docs are **manual UI actions**, not CI-triggered; deployment = GitHub deployment records, not an actual deploy. |
| **LLMOps: model versions, prompts, datasets, perf, tokens, agent trajectories, eval results** | 🟡 | `llmops/tracing.py` → `LLMTrace` (model, prompt, completion, tokens, latency, TTFT, cost) + `GET /api/ops/summary` | No **prompt registry/versioning**, no **dataset registry**, no persisted **agent trajectories** (graph node transitions aren't stored as trajectories), no **evaluation registry/dashboard**, no model-version tracking, no drift/alerts, no trace-explorer UI. |
| **React/TS web app + FastAPI backend** | ✅ | 8 screens + Login/Settings, TanStack Query, Zustand, SSE; FastAPI + SQLModel + LangGraph + MCP + Postgres | Well implemented. Minor: no pagination/search; single-admin auth. |

### §3 LLM Security

| Brief threat | Status | Evidence | Gap |
|---|---|---|---|
| Prompt injection & **indirect injection via source/repos/issues/docs** | 🟡 | `security/input_filter.py` (regex) applied to **agent chat text only** (`api/agents.py:329`) | **Repo files/diffs/PR content are injected into prompts (analyze, agents context, tests, evaluation) without scanning** → indirect injection is unguarded. |
| Jailbreaking | 🟡 | 3–4 regex patterns | No robustness eval / red-team set; trivially bypassable (regex-only, "demo-grade" per its own docstring). |
| Data leakage (code, creds, keys) | 🟡 | `output_filter` redacts AWS keys/JWTs/PEM/GitHub tokens **from tool output**; PAT stored Fernet-encrypted | Only 4 regexes; **no egress filter on model completions**, **no secret scrubbing of inbound source** before it is sent to the model. |
| Malicious code gen / unsafe commands | 🟡 | Generated tests run in `--network=none --read-only --tmpfs /tmp -m 512m` sandbox | Sandbox only wraps **tests**; patches/comments are posted without policy checks; no unsafe-shell-command detector. |
| MCP/tool security (excess permission, unauthorized execution) | 🟡 | `allowlist.py` + destructive-tool approval + audit | Allowlist is static; tools are internal, not real MCP servers; no scoped credentials per tool. |
| Supply-chain / repo poisoning | ❌ | — | No dependency/manifest/typosquat/CVE scanning of the target repo. |
| Insecure output handling | 🟡 | HTML/JSON parsed, code fenced | No schema validation of model JSON beyond try/except; no validation of generated patches before GitHub post. |
| Excessive agent autonomy | 🟡 | Manual `stop` endpoint, in-process `_ACTIVE_RUNS` | No step/token/cost budget, no loop guard, no auto-approval policy, no hard kill-switch. |
| Least-privilege, sandbox, I/O validation, secret filtering, human approval, audit | 🟡 | All six present as **runtime-toggled safeguards** (`security/flags.py`, `pipeline.py`) | Solid foundation; see row-level gaps above. |

### §4 Experimental evaluation

| Requirement | Status | Evidence | Gap |
|---|---|---|---|
| Reproducible pipeline **SLM → FT → Quant → Token → Agentic → Tasks** | 🟡 | Live benchmark over 6 tasks + offline Kaggle study | Stages **FT, Quant, Token-optimization, Agentic** are not independently measured; no stage-by-stage harness. |
| Code correctness / pass@k | 🟡 | pass@1, compile rate computed live | **pass@k (k>1) missing.** |
| Unit-test pass rate / coverage | 🟡 | valid-suite rate, sandbox coverage | Coverage is measured for repo files, **not as a benchmark metric across tasks**. |
| Bug-detection precision/recall/F1 | ✅ | computed live (`_aggregate_benchmark_task`) | — |
| Code-quality metrics | 🟡 | quality screen metrics | **not part of the benchmark harness.** |
| Vulnerability detection | ❌ | — | No vuln-detection metric in evaluation. |
| Compilation/execution success | ✅ | `compileSuccess`, execution pass | — |
| Hallucination / error rate | ❌ | — | Not measured. |
| Inference latency / TTFT / tokens-per-sec | 🟡 | latency + tokens/sec measured; TTFT available from gateway | TTFT not aggregated into benchmark output. |
| GPU/CPU memory | 🟡 | CPU/RAM proxy via `/v1/gpu/stats` | No real GPU memory; not attributed per run. |
| Input/output tokens, cost per task | 🟡 | tokens recorded; cost via `PRICE_PER_1K_TOKENS` (flat 0.0009) | Cost model is a placeholder; not per-task in benchmark. |
| Energy consumption | ❌ | — | Not measured. |
| **Ablations:** base vs FT · FP16 vs INT8/INT4 · standard vs optimized prompt · full vs reduced context · single vs multi-agent | ❌ | `ablations` column stores `{"items": …}` per-item dumps | **No ablation runner at all** (offline study's `limitations` explicitly say only Q4_K_M was measured). |

### §5 Expected deliverable

The end-to-end flow is **largely delivered**. The remaining brief-defining research gap is the
**rigorous ablation/metric study (❌)** run inside the app. Fine-tuning is deliberately **external
(Google Colab)** — it only needs its Colab notebook documented for reproducibility, and Phi is out of
scope. Deployment "assistance" is GitHub-deployment records only, and "Monitoring/Audit" exists
(LLMTrace + AuditLog) but lacks the registry/dashboard depth.

---

## 3. Missing features (prioritized)

### P0 — Brief-critical (present in brief, absent in app)
1. **Ablation study runner.** Automate: base-vs-SFT, FP16-vs-INT8-vs-INT4, standard-vs-optimized prompt, full-vs-reduced context, single-vs-multi-agent — reusing the existing benchmark harness so results are reproducible and stored as `EvaluationRun` rows.
2. **LLM Security research harness.** A red-team/injection dataset + measured detection rates (indirect injection via repo files, jailbreak, leakage) to match the brief's security *evaluation* angle — not just toggles.

### P1 — High impact
3. **Document external fine-tuning (Google Colab).** Fine-tuning is out of app scope (no local GPU): commit a reproducible Colab notebook (Unsloth QLoRA — dataset, hyperparameters, 4-bit config, adapter export) plus an in-app way to register the resulting adapter tag. The serving path already works (`slm-qwen15-sft-v3`).
4. **Real MCP** (SDK-based server + at least one external server: GitHub / SQLite / issue tracker) behind the existing allowlist/pipeline.
5. **CI/CD workflow that runs the assistant** (`.github/workflows/devslm.yml`): on PR → AI review, test generation + sandbox run, quality scan, comment results; on push → docs + deployment assistance.
6. **Missing metrics:** pass@k, hallucination/error rate, per-run GPU/CPU memory, cost-per-task, energy (RAPID/RAPL estimate).
7. **Indirect-injection defense:** run `input_filter` (and add an injection-focused detector) on **repo file/diff/PR content** before it enters any prompt; add inbound secret scrubbing.
8. **Supply-chain scan:** manifest/dependency parsing + CVE/typosquat checks on the target repo; feed results into the Security screen + evaluation.

### P2 — Medium
9. **True multi-agent graph:** conditional routing, tool-calling loop, planner agent, persisted **agent trajectories** (feeds LLMOps).
10. **Benchmark breadth:** add a third Qwen size/variant (Phi is out of scope by decision) to strengthen the baseline-vs-fine-tuned comparison.
11. **LLMOps registries:** prompt registry (versions + hashes), dataset registry, evaluation registry/dashboard, trace explorer.
12. **Quality depth:** wire real analyzers (ruff/mypy/ESLint/SonarQube), add technical-debt + multi-language, replace heuristic complexity.
13. **Test depth:** real integration/API scaffolds, regression generator, and a "fix failing test" loop.
14. **Autonomy controls:** per-run step/token/cost budgets, loop guards, approval policies, hard kill-switch.

### P3 — Housekeeping / correctness (found live)
15. **Fix the failing test** `test_environments_are_configuration_rows` (monkeypatch `settings.deploy_*_url` so it is env-independent).
16. **Rotate the GitHub PAT in `.env`** and confirm `.env` is git-ignored (a live token is present in the workspace). Never commit it.
17. **Fix stale docs.** `guide.md`, `docs/contract.md`, `docs/realism-audit.md`, `prompt.md` still describe the removed `mock-llm` track and reference non-existent artifacts (`mock-llm/`, `demo.spec.ts`, 12 seeded repos). They contradict the current real-gateway design and will confuse the grader.
18. **Reconcile the README** ("fine-tuning out of scope") with the brief, and document the fine-tuning/ablation story once added.

---

## 4. What the app does *well* (keep)

- **Real data end-to-end** — live GitHub (repos, trees, files, PRs, diffs, Actions, deployments), live Qwen tags behind the inference gateway, Postgres persistence, real Docker sandbox. No fixtures in production paths.
- **Full security pipeline** — six runtime safeguards wired through one pipeline (`security/pipeline.py`), append-only audit log, HMAC webhook verification, Fernet-encrypted token storage.
- **Human-in-the-loop deployment chain** — promote/rollback → `Approval` row → Security approve → real GitHub deployment + environment version update.
- **Benchmark harness quality** — deterministic scoring against private references, honest `available:false`/empty-state behavior, distinct per-task metrics (F1, EM, edit-sim, ROUGE-L, valid-suite).
- **LLMOps tracing** — per-call tokens/latency/TTFT/cost feeding `/api/ops/summary`.
- **Clean frontend** — 8 screens, SSE streaming, error-code-specific states, type-safe API layer.

---

## 5. Suggested roadmap to close the brief

| Phase | Deliverable | Maps to brief |
|---|---|---|
| A | External Colab fine-tuning: reproducible Unsloth QLoRA notebook + in-app adapter registration | §2 Efficient fine-tuning |
| B | Ablation runner over the existing harness (5 ablations) + full metric set (pass@k, hallucination, memory, cost, energy) | §4 Experimental evaluation |
| C | Add a third Qwen size/variant; comparison table (Phi excluded by decision) | §2 Benchmarking |
| D | Real MCP server + external tool servers; CI workflow that invokes the assistant | §2 MCP + DevOps |
| E | Security research harness (indirect injection, jailbreak, leakage, supply-chain) + autonomy budgets | §3 LLM Security |
| F | LLMOps registries + agent trajectories; docs cleanup; fix failing test; rotate token | §2 LLMOps + housekeeping |

---

*Evidence for every claim above was gathered from the repository source and from the live stack on 2026-12-15. Latency figures reflect the CPU-only host and will differ on GPU.*
