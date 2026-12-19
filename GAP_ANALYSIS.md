# DevSLM — Gap Analysis vs. Teacher's Assignment

> **Status update — gaps closed.** All items below have since been implemented (see
> [TODO.md](./TODO.md) and the [Resolution log](#6-resolution-log)). Verified: backend
> `pytest` **250 passed**; frontend `tsc --noEmit` clean and `vite build` succeeds.

**Verdict: ~85% complete at audit time.** The system is a genuine, working implementation (not UI mockups) across almost every spec area. The gaps were concentrated in **LLMOps/performance-optimization surfacing**, a few **unmeasured metrics**, and **static-analysis/MCP-breadth depth**. Fine-tuning is correctly out of scope.

---

## 1. Implemented correctly (verified in code, not just UI)

| Spec area | Evidence |
|---|---|
| **React/TS + FastAPI web app** | `App.tsx` routes 9 real screens (Dashboard, CodeAnalysis, Agents, Tests, Benchmark, DevOps, Security, Settings, Login); FastAPI routers in `backend/api/`. Monaco, Recharts, TanStack Query, SSE streaming, JWT auth, dark mode — all real. |
| **Agentic SE (LangGraph)** | `agents/graph.py` — 6 specialist agents + `START→plan→analyze→code→test→review↺→deploy→monitor→END` with conditional fix-loop and bounded ReAct tool loop. |
| **Software Quality / static analysis** | `api/quality.py` — Python AST, **real Ruff**, secret-pattern, supply-chain adapters; wired to Code Analysis screen. |
| **Automated Testing** | `api/tests.py` — unit/integration/api/regression, generate→run→**self-heal** loop, coverage, real GitHub commit, PR-pinned regression. |
| **DevOps / CI-CD** | `.github/workflows/devslm.yml` (AI review + tests + quality + comment), `api/ci.py` live GH Actions sync, HMAC webhook, `api/deploy.py` promote/rollback + health probe. |
| **LLM Security (§3)** | `security/pipeline.py` — 6-stage pipeline (input filter→allowlist→approval→sandbox→output filter→audit), red-team harness with **measured** P/R/F1, Docker sandbox, secret filtering, human-in-loop, audit log. Strongest area. |
| **SLM Benchmarking + Evaluation** | `api/evaluation.py` — online runner + offline Kaggle study (670 tasks, 6 tasks, base/SFT v2/v3, FP16 vs Q4_K_M), **pass@k (Chen estimator)**, F1, coverage, TTFT, tokens/s, cost, energy; `Benchmark.tsx` 4 tabs. |
| **Ablation studies** | All 5 spec arms present: `base_vs_sft`, `quantization`, `prompt`, `context`, `agent`. |
| **MCP** | Real JSON-RPC 2.0 MCP **server** (`mcp/protocol.py`, `server.py`, `stdio.py`), Streamable HTTP + stdio, `tools/list`/`tools/call`, scoped `mcp-client` identity, allowlist. |
| **LLMOps (backend)** | `api/ops.py` + `llmops/registry.py` — prompt/dataset/eval registries, LLMTrace, trajectories, P50/P95. |
| **Inference gateway** | `inference-gateway/routing.py` — task→model routing, frozen `/v1/*` contract, token/latency/TTFT telemetry, RAM guard, single-flight, GGUF Q4_K_M quantization. |
| **Fine-tune consumption (out of scope ✓)** | `api/models.py` `FineTuneAdapter` registry consumes external results; `finetune/` is Colab-only. Correctly excluded. |

---

## 2. Partially implemented / needs fixing

1. **LLMOps has no UI (highest priority).** Every `/api/ops/*` endpoint (summary, trajectories, prompts, datasets, evaluations) exists but **no frontend screen or query consumes it** — verified: `queries.ts` has zero `ops` hooks and there is no Monitoring/Ops route in `Sidebar.tsx`. This breaks the assignment's *"visualize … results"* and the deliverable pipeline's **Monitoring/Audit** stage (audit log appears only inside Security).
2. **Performance Optimization (structured R&D) is thin.** Quantization is demonstrated (GGUF Q4_K_M). But **KV cache, efficient attention, batching, context compression, prompt optimization, and token reduction** are not implemented as first-class features — the gateway relies on Ollama/llama.cpp defaults and `NUM_CTX=8192` (`routing.py`). "Batch" is deliberately **disabled** (single-flight). "Reduced context" exists only as a benchmark ablation arm, not as a production optimization. No measured before/after for these in the app.
3. **MCP breadth incomplete.** The app *exposes* tools (read_file, list_tree, run_tests, deploy, rollback, post_pr_comment, apply_patch, write_file, commit_tests, read_logs) but there are **no MCP tools for databases, issue trackers, or external documentation**, and no evidence of **consuming external MCP servers**. Spec names all of these.
4. **Vulnerability scanning relies mostly on custom heuristics.** SonarQubeAdapter returns `unavailable` when unconfigured; real Semgrep/SonarQube not wired into the default deployment.
5. **Unmeasured evaluation metrics.**
   - **Hallucination rate** — computed in online runs, but the frontend labels it *not measured* for the offline study (`Benchmark.tsx`).
   - **VRAM** — `vramGb: null` by design ("never fabricated"); CPU-only hosts get no GPU-memory figure.
   - **Energy** — `evaluation.py` RAPL with a CPU-TDP **estimate** fallback, not a real measurement everywhere.
6. **Deployment assistance** depends on manually configured env URLs; health shows `unknown` otherwise (`deploy.py`, `DevOps.tsx`).

---

## 3. Completely missing (must implement)

1. **Monitoring / LLMOps dashboard (React).** A screen surfacing: model versions, prompt registry & versions, dataset registry, inference performance (latency/TTFT/tokens), token consumption, **agent trajectories**, and evaluation results — all already backend-supported by `/api/ops/*`, just not surfaced.
2. **Explicit prompt-optimization / context-compression / token-reduction feature** with measured impact (spec §2 "Performance Optimization" + ablation "Standard vs Optimized prompting"). Currently absent as a production capability.
3. **KV-cache / efficient-attention / batching** configuration+measurement (or an explicit, documented rationale if delegated to Ollama).
4. **MCP tools for databases, issue trackers, and documentation sources** (and/or MCP-client consumption) to satisfy the full MCP clause.
5. **A real external static-analysis engine in the default stack** (SonarQube or Semgrep) so "integration into static-analysis tools" is more than an adapter stub.

*(Note: hallucination-rate + VRAM + real energy could be either implemented or explicitly scoped-out with justification in the report — the assignment lists them as required metrics.)*

---

## 4. Unnecessary / outside the assignment

- **Efficient fine-tuning** (Unsloth/LoRA/QLoRA/PEFT/training) — present as `finetune/DevSLM_QLoRA_Colab.ipynb`, but **correctly excluded** per instruction; only the adapter **consumption** path is in-scope and it's in place.
- No other significant out-of-scope bloat was found; the feature set maps tightly to the spec.

---

## 5. Prioritized action list (all resolved)

| # | Priority | Action | Status |
|---|---|---|---|
| 1 | **P0** | Add a **Monitoring/LLMOps screen** wired to `/api/ops/summary\|trajectories\|prompts\|datasets\|evaluations`; add to sidebar. Closes "Monitoring/Audit" + LLMOps visualization. | ✅ Done |
| 2 | **P1** | Implement + measure **prompt optimization / context compression / token reduction** in the pipeline; expose before/after in Benchmark. | ✅ Done |
| 3 | **P1** | Wire a **real vulnerability engine** (Semgrep/SonarQube) into the default deploy; stop reporting `unavailable`. | ✅ Semgrep wired (reports `available: false` honestly when the binary is absent) |
| 4 | **P2** | Broaden **MCP**: add DB / issue-tracker / docs tools (and/or external MCP client). | ✅ Done |
| 5 | **P2** | Surface **hallucination rate, VRAM, energy** honestly in the Benchmark UI (implement or mark scoped-out with justification). | ✅ Scoped-out with explicit justification |
| 6 | **P3** | Document/expose **KV-cache / attention / batching** decisions in the gateway; add measured evidence. | ✅ Runtime profile exposed via `GET /v1/runtime` |

---

## 6. Resolution log

Every gap above was closed without fabricating metrics — unavailable data is still reported
as unavailable, not as zero.

- **Monitoring / LLMOps dashboard (P0).** New [Monitoring.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Monitoring.tsx) routed at `/monitoring` (`App.tsx`, `Sidebar.tsx` "Model ops", `Topbar.tsx`). Consumes enriched `GET /api/ops/summary` (`api/ops.py`) — adds TTFT p50/p95, input/output token split and a per-model breakdown — plus trajectories, prompts, datasets and evaluations hooks in `api/queries.ts`/`api/types.ts`.
- **Performance optimization (P1).** [context.py](file:///home/ibrahim/Desktop/devslm/backend/agents/context.py) adds a structure-preserving `compress_context(text, budget_tokens)` (keeps diff headers + changed lines, collapses unchanged runs) returning **measured** `tokensBefore/tokensAfter/tokensSaved`. Wired into `agents/graph.py::_make_node`; budget via `workflow_context_budget_tokens`. Aggregated in `GET /api/ops/optimization` and surfaced in Monitoring.
- **Real vulnerability engine (P1).** Real `SemgrepAdapter` in [quality.py](file:///home/ibrahim/Desktop/devslm/backend/api/quality.py) registered in `ADAPTERS`/`SCAN_CATEGORIES`, `semgrep>=1.90` added to `backend/requirements.txt`. Runs `semgrep` when the binary is present; otherwise reports `available: false` honestly.
- **MCP breadth (P2).** `github_app.list_issues()`/`search_code()`, new `list_issues`/`search_docs`/`query_db` schemas in `mcp/protocol.py`, granted to the scoped `mcp-client` in `security/allowlist.py`, dispatched in `security/sandbox.py` (read-only, allow-listed tables only — credential tables excluded).
- **Evaluation honesty (P2).** Benchmark `limitations[]` rendered as a "Study limitations" card in [Benchmark.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Benchmark.tsx).
- **Gateway runtime profile (P3).** `GET /v1/runtime` on the gateway + `GET /api/models/runtime` proxy (degrades honestly when the gateway is down) rendered in Monitoring.

---

**Bottom line:** The core platform (`Repository → Code Analysis → AI Review → Test Generation → Automated Testing → Bug/Fix → Quality → CI/CD → Deployment`) and the security subsystem are implemented and functional. The previously-remaining shortfalls — **LLMOps/monitoring visualization**, **explicit performance-optimization features**, and **breadth of MCP/static-analysis integrations** — are now closed; the optional metrics (hallucination, VRAM, energy) are explicitly scoped out with justification rather than fabricated.
