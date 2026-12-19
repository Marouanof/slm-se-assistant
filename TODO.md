# DevSLM — Gap Completion TODO

Goal: close every gap identified in [GAP_ANALYSIS.md](./GAP_ANALYSIS.md) against the
teacher's assignment. Fine-tuning (Unsloth/LoRA/QLoRA/PEFT) stays out of scope; the app
only *consumes* the externally trained adapters.

Legend: `[ ]` todo · `[~]` in progress · `[x]` done

---

## P0 — Monitoring / LLMOps dashboard (React)

Backend `/api/ops/*` already exists but nothing in the UI consumes it. Closes the
"Monitoring/Audit" deliverable stage and the LLMOps "visualize results" requirement.

- [x] Enrich `GET /api/ops/summary`: add TTFT p50/p95, input/output token split, and a per-model breakdown (model-version monitoring).
- [x] Add `api/types.ts` interfaces for the ops payloads (summary, trajectories, prompts, datasets, evaluations).
- [x] Add `api/queries.ts` hooks: `useOpsSummary`, `useTrajectories`, `usePrompts`, `useDatasets`, `useEvaluations`.
- [x] Create `screens/Monitoring.tsx`: KPI tiles (requests/day, tokens, cost, p50/p95 latency, TTFT), model-version table, prompt-registry viewer, dataset registry, evaluation index, and a trajectory/trace explorer.
- [x] Route + nav: add `/monitoring` to `App.tsx`, `Sidebar.tsx` ("Model ops" group), and `Topbar.tsx` titles.

## P1 — Performance optimization as a product feature

- [x] Add `agents/context.py`: token estimator + structure-preserving diff/context compression (`compress_context`) with a token budget.
- [x] Wire compression into the workflow prompt builder (`agents/graph.py::_make_node`) and record tokens saved per trajectory step.
- [x] Surface measured context/token savings in the Monitoring screen (aggregate from trajectories).
- [x] Expose the gateway runtime profile (quantization tag, `num_ctx`, threads, single-flight, greedy decoding) via `GET /v1/runtime`; render it in Monitoring/Optimisations.

## P1 — Real vulnerability engine in the default stack

- [x] Add a real `SemgrepAdapter` to `api/quality.py` (runs `semgrep` when installed, else reports `available: false` honestly).
- [x] Add `semgrep` to `backend/requirements.txt`; register the adapter in `ADAPTERS` + `SCAN_CATEGORIES`.

## P2 — MCP breadth: documentation, issue trackers, databases

- [x] `integrations/github_app.py`: add `list_issues()` and `search_code()` (real GitHub API).
- [x] `mcp/protocol.py`: add tool schemas for `list_issues`, `search_docs`, `query_db`.
- [x] `security/allowlist.py`: grant the new read-only tools to the scoped `mcp-client` identity.
- [x] `security/sandbox.py`: dispatch the three new tools (GitHub issues / repo doc search / read-only allow-listed DB query).

## P2 — Evaluation honesty (hallucination / VRAM / energy)

- [x] Surface the benchmark `limitations[]` list in the Benchmark screen so unmeasured metrics (hallucination, VRAM, energy) are explicitly scoped-out with justification rather than only a dashed callout.

## Verification

- [x] Backend imports cleanly; `pytest` passes (added tests for new modules). — **250 passed** in `devslm-backend-1`.
- [x] Frontend type-checks / builds. — `tsc --noEmit` clean; `vite build` succeeded.
- [x] Update [GAP_ANALYSIS.md](./GAP_ANALYSIS.md) status once complete.
