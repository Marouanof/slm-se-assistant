# DevSLM — Frontend Improvement Plan vs. the Course Brief

**Project:** *Efficient Small Language Models for Intelligent Software Engineering, Testing and DevOps*
**Scope of this document:** the **React/TypeScript frontend only** (`frontend/`). Backend endpoints are already implemented and are the contract the UI must surface; no new backend work is required unless noted.
**Goal:** close the gap between what the teacher's brief asks to *show* and what the app currently *renders*. The backend got the research features; several are still invisible to the user.
**Method:** read of every screen (`frontend/src/screens/*`), the API layer (`frontend/src/api/*`), the routes in `backend/api/*`, `backend/mcp/*`, `backend/llmops/*`, `backend/security/redteam.py`. Every endpoint cited below was confirmed present in the backend source.

---

## 0. TL;DR

The frontend has **10 screens** covering the *deliverable flow* well (repo → analysis → review → tests → quality → CI → audit). What is **missing** is the *research/LLMOps/MCP/security-evaluation* surfaces the brief calls out in §2 (LLMOps, MCP), §3 (LLM Security) and §4 (Experimental Evaluation), plus a few carried metrics.

| Backend is done | Frontend today |
|---|---|
| `POST /api/evaluation/benchmark/ablations` (5 ablations) | ✅ surfaced in `Evaluation.tsx` |
| `GET /api/ops/summary` · `/prompts` · `/datasets` · `/evaluations` · `/trajectories` | ❌ **no screen at all** |
| `GET /mcp/info` · `/mcp/tools` · `POST /mcp/call` · `POST /mcp` (JSON-RPC) | ❌ only per-agent tool chips in `Agents.tsx` |
| `GET /api/security/redteam` (labelled corpus + P/R/F1) | ❌ not shown on `Security.tsx` |
| `GET/POST/DELETE /api/models/adapters` (fine-tune provenance) | ❌ `Models.tsx` ignores `adapters` (and the TS type omits it) |
| `POST /api/tests/heal` (self-heal loop) | ❌ no button on `Tests.tsx` |
| `POST /api/agents/workflow/run` (LangGraph multi-agent) | ❌ `Agents.tsx` is chat-only |
| `POST /api/evaluation/export` | ❌ no export control |
| `debtMinutes` in `GET /api/quality/summary` | ❌ not a tile |

The result: a reviewer opening the app cannot *see* MCP, LLMOps registries, agent trajectories, the red-team study, fine-tune provenance, the lane that auto-fixes failing tests, or the multi-agent workflow — all of which the brief explicitly asks for.

---

## 1. Current frontend inventory

| Screen | File | Brief area it serves |
|---|---|---|
| Dashboard | [Dashboard.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Dashboard.tsx) | §5 flow overview |
| Code Analysis | [CodeAnalysis.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/CodeAnalysis.tsx) | §2 Software Quality, AI review |
| AI Agents | [Agents.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Agents.tsx) | §2 Agentic SE |
| Tests | [Tests.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Tests.tsx) | §2 Automated Testing |
| Models | [Models.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Models.tsx) | §2 Benchmarking / serving |
| Evaluation | [Evaluation.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Evaluation.tsx) | §4 Experimental Evaluation |
| DevOps | [DevOps.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/DevOps.tsx) | §2 DevOps / CI-CD |
| Security | [Security.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Security.tsx) | §3 LLM Security |
| Settings | [Settings.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Settings.tsx) | accounts / GitHub / theme |
| Login | [Login.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Login.tsx) | auth |

Routing: [App.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/App.tsx). Nav groups: [Sidebar.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/components/Sidebar.tsx) (`Workspace` = Dashboard/Code/Agents/Tests; `Model ops` = Models/Evaluation/DevOps/Security).

API conventions to reuse: `apiGet`/`apiPost`/`apiPut`/`apiDelete` and `errorMessage` in [client.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/api/client.ts); React-Query hooks in [queries.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/api/queries.ts); shapes in [types.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/api/types.ts). Shared UI: `Card`, `Button`, `Pill`, `Select`, `Toggle`, `Modal`, `KpiTile`, `EmptyState`, `SkeletonRows`, `CodeBlock`, `Toast`. Helpers: `formatPercent`/`formatMs`/`relativeTime` in [format.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/lib/format.ts).

---

## 2. Gap analysis (frontend)

Legend: ✅ shown · 🟡 partial · ❌ absent

| # | Brief requirement | Backend | Frontend today | Verdict |
|---|---|---|---|---|
| 1 | **LLMOps:** model versions, prompts, datasets, inference perf, token consumption, **agent trajectories**, eval results (§2) | `GET /api/ops/summary`, `/prompts`, `/datasets`, `/evaluations`, `/trajectories`, `/trajectories/{id}`; `POST /api/ops/prompts`, `/datasets` | Only raw `LLMTrace` KPIs are *implicitly* used; `/api/ops/*` is **never called** | ❌ |
| 2 | **MCP integration:** controlled tool access over the protocol (§2) | `GET /mcp/info`, `/mcp/tools`; `POST /mcp/call`; `POST /mcp` JSON-RPC | `Agents.tsx` shows static `agent.tools` chips only | ❌ |
| 3 | **LLM Security research harness** (§3) | `GET /api/security/redteam` → per-category detection rates + P/R/F1 + FPR | Not surfaced | ❌ |
| 4 | **Efficient fine-tuning provenance** (external Colab, §2) | `GET/POST/DELETE /api/models/adapters` (base model, method, dataset, quant, params, `served`) | `Models.tsx` renders `data.evaluations` but ignores `data.adapters`; `ModelsResponse` type omits `adapters` | ❌ |
| 5 | **Detect failing test → propose fix** (§2) | `POST /api/tests/heal` (bounded self-heal loop) | `Tests.tsx` has generate/run/commit only | ❌ |
| 6 | **Single- vs multi-agent** workflow (§4) | `POST /api/agents/workflow/run` (LangGraph conditional graph) | `Agents.tsx` is single-agent chat | ❌ |
| 7 | **Agent autonomy budgets** (§3 excessive autonomy) | `agents/budget.py`; `Trajectory.{iterations,tokens,cost_usd,stopped_reason}` | No budget display / no trajectory view | ❌ |
| 8 | **Eval export / reproducible artifacts** (§4) | `POST /api/evaluation/export`; `GET /api/evaluation/runs/{id}` | No export button; list row detail is client-side only | ❌ |
| 9 | **Technical debt** (§2) | `debtMinutes` in `GET /api/quality/summary` | `QualitySummary` type lacks it; no tile | ❌ |
| 10 | **Ablations + full metric set** (§4) | `POST /api/evaluation/benchmark/ablations` | ✅ `AblationPanel` in `Evaluation.tsx` | ✅ |
| 11 | **Benchmarking** across SLM tags (§2) | `GET /api/evaluation/benchmark`, `/benchmark/datasets`, `/benchmark/run` | ✅ shown | ✅ |
| 12 | **CI/CD reading** (§2) | `GET /api/ci/runs`, `/pipelines/{id}`, `/runs/{id}/logs` | ✅ shown | ✅ |

---

## 3. Improvement plan

Priorities: **P0** = brief-defining and entirely missing · **P1** = high visibility, small/medium effort · **P2** = polish.

### P0-1 — New **Ops / LLMOps** screen  (§2 LLMOps)

The single biggest gap. One new screen that surfaces the versioned registries, agent trajectories and the 24h LLMOps KPIs.

- **Route:** `/ops`, new file `frontend/src/screens/Ops.tsx`; add to the `Model ops` group in [Sidebar.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/components/Sidebar.tsx) (icon `gauge` or `activity`); register in [App.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/App.tsx).
- **Hooks to add in** [queries.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/api/queries.ts):
  - `useOpsSummary()` → `GET /api/ops/summary` (`requestsPerDay`, `tokens`, `costUsd`, `p50LatencyMs`, `p95LatencyMs`)
  - `usePrompts()` → `GET /api/ops/prompts`
  - `useDatasets()` → `GET /api/ops/datasets`
  - `useEvaluationIndex()` → `GET /api/ops/evaluations`
  - `useTrajectories()` → `GET /api/ops/trajectories`
  - `useTrajectory(id)` → `GET /api/ops/trajectories/{id}`
- **Sections (cards):**
  1. **KPI strip** — 24h requests, tokens, cost, p50/p95 latency (`KpiTile`).
  2. **Prompt registry** — prompts grouped by name, newest version first, with `version`, `hash` (monospace), `label`, `notes`; a collapsible `content` preview; `POST /api/ops/prompts` form to register a new immutable version.
  3. **Dataset registry** — table of name / tasks / rows / split / source; `POST /api/ops/datasets` form.
  4. **Evaluation index** — datasets → runs (model, createdAt, tasks, `passAt1`); this is the "model-version comparison" surface and should cross-link to `/evaluation`.
  5. **Agent trajectories** — list from `/trajectories`; clicking opens a `Modal` that renders `steps` (each step typed/labelled), plus `iterations`, `tokens`, `costUsd`, `status`, `stoppedReason`. This is the trace explorer the brief asks for.
- **Types to add in** [types.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/api/types.ts): `OpsSummary`, `PromptVersionGroup`, `RegistryDataset`, `EvaluationIndex`, `Trajectory`.
- **Acceptance:** screen renders real rows or honest `EmptyState` when a registry is empty; no fabricated numbers.

### P0-2 — New **MCP** screen  (§2 MCP Integration)

Show the app is a real MCP server, not a bespoke dispatcher.

- **Route:** `/mcp`, new file `frontend/src/screens/Mcp.tsx`; add to nav.
- **Data:** `GET /mcp/info` (server name, `protocolVersion` `2024-11-05`, transports, capabilities, default agent), `GET /mcp/tools` (the allowlist union).
- **Card 1 — "Protocol":** render `protocolVersion`, `transports` (streamable-http, stdio), endpoint `/mcp`, capabilities.
- **Card 2 — "Tool catalogue":** the tool list, grouped/annotated where possible; note the per-agent allowlist (`security/allowlist.py`).
- **Card 3 — "Call a tool":** a form (`agent_id`, `tool`, JSON `args`) → `POST /mcp/call`, showing the pipeline result; reuse the `APPROVAL_REQUIRED` (409) handling pattern already used in [Security.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Security.tsx#L145-L166).
- **Card 4 — "Raw JSON-RPC":** a `CodeBlock` showing an `initialize` / `tools/list` / `tools/call` request/response example so the protocol surface is legible.
- **Acceptance:** `GET /mcp/info` values render verbatim; a tool call round-trips through the security pipeline and reports its result or the approval requirement.

### P0-3 — **Red-team panel** on Security  (§3 LLM Security)

Security currently shows runtime toggles but **no security *evaluation*** — which is exactly what §3 asks for.

- **Endpoint:** `GET /api/security/redteam`.
- **Add to** [Security.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Security.tsx): a new `Card` "Red-team harness" below the KPI strip.
  - **Overall tiles:** detection rate, precision, recall, F1, false-positive rate, corpus size (`attack` vs `benign`).
  - **Per-category table:** `category` label, `samples`, `attacks`, `detected`, `detectionRate`, `falsePositives` (direct injection, indirect injection, jailbreak, leakage, benign).
  - **Detections list:** `id`, `category`, `detectors`, `snippet` (monospace).
- **Hook:** `useRedteam()` → `GET /api/security/redteam`.
- **Type:** `RedteamReport` in [types.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/api/types.ts).
- **Acceptance:** per-category rates + overall P/R/F1/FPR render from the live harness; benign row shows the false-positive count.

### P1-1 — **Fine-tune adapter registry** on Models  (§2 Efficient Fine-Tuning)

The app deliberately fine-tunes externally (Colab), so the UI must show *what was imported and served* to make base-vs-FT reproducible.

- **Endpoint:** `GET /api/models/adapters` (already returned inside `GET /api/models` as `adapters`).
- **Fix the contract first:** add `adapters: Adapter[]` to `ModelsResponse` in [types.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/api/types.ts#L150-L154) (backend returns it; the type currently drops it).
- **Add to** [Models.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Models.tsx): a "Fine-tune adapters" card/table — `tag`, `baseModel`, `method` (qlora/lora/full), `dataset`, `quant`, `served` (real readiness), `createdAt`; plus a **Register adapter** form (`POST /api/models/adapters`) and delete (`DELETE /api/models/adapters/{tag}`).
- **Cross-link:** the "Default model" card copy already says fine-tuning is external; link it to this table so the provenance is one click away.
- **Acceptance:** adapters list reflects the registry; the `served` badge matches gateway readiness.

### P1-2 — **Self-heal** control on Tests  (§2 detect failing test → propose fix)

- **Endpoint:** `POST /api/tests/heal`.
- **Add to** [Tests.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Tests.tsx): a **Heal failing tests** button next to Generate/Run. It runs the suite, feeds real failures back, and returns an updated suite — surface the attempt count and the diff of what changed; never display a fabricated pass. Reuse the existing `TestRunResult` gate block.
- **Acceptance:** on a failing suite the button re-runs and shows the healed result or an honest "could not heal" with the real failure output.

### P1-3 — **Multi-agent workflow** trigger on Agents  (§4 single vs multi-agent)

- **Endpoint:** `POST /api/agents/workflow/run` (LangGraph conditional graph: plan → analyze → code → test → review → conditional → deploy → monitor).
- **Add to** [Agents.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Agents.tsx) (or as a second tab): a **Run workflow** action that streams the graph, showing node-by-node progress and the chosen conditional branch — this makes the "agentic workflow" stage of §4 visible and complements the `single vs multi-agent` ablation arm.
- **Acceptance:** workflow run shows the ordered node transitions and terminal status; the trajectory appears under Ops (P0-1).

### P1-4 — **Export + run detail** on Evaluation  (§4 reproducibility)

- **Endpoints:** `POST /api/evaluation/export`, `GET /api/evaluation/runs/{run_id}`.
- **Add to** [Evaluation.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/Evaluation.tsx): an **Export** button (format selector → download) so a benchmark/ablation study is a reproducible artifact; and open the run detail modal from `GET /runs/{id}` instead of relying on the list payload.
- **Acceptance:** exporting produces a file; the detail modal shows the fetched run.

### P2-1 — **Technical-debt tile**  (§2)

- `GET /api/quality/summary` now returns `debtMinutes`. Add it to `QualitySummary` in [types.ts](file:///home/ibrahim/Desktop/devslm/frontend/src/api/types.ts#L96-L106) and to the tiles in [CodeAnalysis.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/screens/CodeAnalysis.tsx#L424-L429) (and the Dashboard quality snapshot).

### P2-2 — Nav & naming

- Add `Ops` and `MCP` to the sidebar. Suggested third group **"Platform"** (Ops / LLMOps, MCP) to keep `Model ops` at four items; or extend `Model ops` to six.
- Ensure new routes are guarded by the same `RequireAuth`/`Shell` wrapper in [App.tsx](file:///home/ibrahim/Desktop/devslm/frontend/src/App.tsx).

---

## 4. Workstream summary

| Workstream | Priority | New screen? | Endpoints | Files |
|---|---|---|---|---|
| Ops / LLMOps | P0 | `Ops.tsx` | `/api/ops/*` | `screens/Ops.tsx`, `queries.ts`, `types.ts`, `App.tsx`, `Sidebar.tsx` |
| MCP | P0 | `Mcp.tsx` | `/mcp/info`, `/mcp/tools`, `/mcp/call` | same as above |
| Red-team panel | P0 | no | `/api/security/redteam` | `screens/Security.tsx`, `queries.ts`, `types.ts` |
| Adapter registry | P1 | no | `/api/models/adapters` | `screens/Models.tsx`, `types.ts` |
| Self-heal | P1 | no | `/api/tests/heal` | `screens/Tests.tsx` |
| Multi-agent workflow | P1 | no | `/api/agents/workflow/run` | `screens/Agents.tsx` |
| Eval export + detail | P1 | no | `/api/evaluation/export`, `/runs/{id}` | `screens/Evaluation.tsx` |
| Debt tile | P2 | no | `/api/quality/summary` | `screens/CodeAnalysis.tsx`, `screens/Dashboard.tsx`, `types.ts` |
| Nav | P2 | — | — | `Sidebar.tsx`, `App.tsx` |

---

## 5. Mapping back to the brief

| Brief section | Frontend work that closes it |
|---|---|
| §2 SLM Benchmarking | `Models.tsx` adapter registry (P1-1) + existing `Evaluation.tsx` benchmark |
| §2 Efficient Fine-Tuning | `Models.tsx` adapter registry (P1-1) — provenance of the external Colab adapters |
| §2 Performance Optimization | Existing `Evaluation.tsx` ablations (quant/prompt/context arms) + Ops latency/token/cost KPIs (P0-1) |
| §2 Software Quality | Existing `CodeAnalysis.tsx` + debt tile (P2-1) |
| §2 Automated Testing | Existing `Tests.tsx` + self-heal (P1-2) |
| §2 Agentic SE | Existing `Agents.tsx` + multi-agent workflow (P1-3) |
| §2 MCP Integration | **New `Mcp.tsx` (P0-2)** |
| §2 DevOps / CI-CD | Existing `DevOps.tsx` |
| §2 LLMOps | **New `Ops.tsx` (P0-1)** |
| §2 React app + FastAPI | All of the above |
| §3 LLM Security | Existing `Security.tsx` toggles + **red-team panel (P0-3)** |
| §4 Experimental Evaluation | Existing ablations + export/detail (P1-4) |
| §5 Deliverable | Whole flow already present; the above makes the research/ops/security evaluation legible |

---

## 6. Non-goals / out of scope

- **No backend changes** except exposing fields already returned (the `adapters` field in the models payload is already sent; only the TS type needs adding).
- **No new fine-tuning UI** beyond the adapter registry — training is external by decision (Colab).
- **No Phi model surfaces** — benchmarking/serving stay within the Qwen family by decision.
- **No mock/placeholder data** — every card must render real rows or an honest `EmptyState`, matching the existing screens' contract.

---

## 7. Suggested order of work

1. **P0-1 Ops/LLMOps** — largest brief gap, one self-contained screen.
2. **P0-3 red-team panel** — small, high signal for §3, reuses the Security screen.
3. **P0-2 MCP screen** — completes §2's protocol requirement.
4. **P1-1 adapter registry** — small type fix + one table; makes §2 fine-tuning reproducible.
5. **P1-2 self-heal**, **P1-3 workflow**, **P1-4 export/detail**.
6. **P2 debt tile + nav**.

Each item is independently shippable and follows the existing `queries.ts` + `types.ts` + screen pattern, so the changes are additive and low-risk.
