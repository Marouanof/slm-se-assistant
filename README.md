<p align="center">
  <img src="assets/devslm-banner.svg" alt="DevSLM — AI-Assisted Software Engineering with Small Language Models" width="100%">
</p>

<p align="center">
  <img src="assets/global-badges.svg" alt="Report version 1.0, SLM profile with six tasks and 670 examples, Q4_K_M CPU deployment, six agents and MCP, MIT license">
</p>

<p align="center">
  <a href="slm-engineering/SLM_README.md">SLM engineering</a> ·
  <a href="backend/PLATFORM_README.md">Platform</a> ·
  <a href="frontend/README.md">Frontend</a> ·
  <a href="slm-engineering/01_benchmark/current/README.md">Research index</a>
</p>

# Global Project Report

| Field | Value |
| --- | --- |
| Project | DevSLM — AI Software Engineering Platform |
| Document | Global project report |
| Repository | [Marouanof/slm-se-assistant](https://github.com/Marouanof/slm-se-assistant) |
| Authors | FAIK Marouane ([@Marouanof](https://github.com/Marouanof)) · IBRAHIM ZARIOUH ([@ibrahimz-dev](https://github.com/ibrahimz-dev)) · OUALLALI Mohammed Amine ([@mohamed-amine-dev](https://github.com/mohamed-amine-dev)) |
| License | MIT |
| Status | Final |

> **Abstract.** DevSLM is an integrated software engineering platform that combines a local-first web workspace, a FastAPI backend, a multi-agent orchestration layer, a secure tool-execution pipeline and a CPU-friendly small language model (SLM) inference stack. The project evaluates six software engineering tasks on 670 execution-based examples, builds and evaluates an SFT v3 adapter with LoRA/QLoRA on Kaggle T4 GPUs, and deploys a two-model Q4_K_M profile through an inference gateway backed by Ollama. The selected deployment preserves FP16 quality within a maximum absolute gap of 0.0241 across the six tasks, completes all 670 examples with zero errors, and runs on a CPU-only laptop with a warm time-to-first-token median of approximately 2.3 seconds. The platform integrates these models into ten application screens, six specialist agents, a seven-node LangGraph workflow, an MCP tool gateway, a six-stage security pipeline and an on-demand GitHub Actions review and scan workflow.

**Keywords:** small language models · code generation · software engineering · LoRA/QLoRA · quantization · CPU inference · multi-agent systems · DevSecOps · model evaluation

> **Key results at a glance**<br>
> **6** software engineering tasks · **670** execution-based examples · **0** evaluation errors<br>
> **≤ 0.0241** maximum absolute gap vs FP16 · **2** Q4_K_M CPU models · **≈ 2.3 s** warm TTFT median<br>
> **6** specialist agents · **10** application screens · **3** contributors

---

## Academic context

<p align="center">
  <img src="assets/fstt-logo-card.svg" alt="Faculté des Sciences et Techniques de Tanger (FST Tanger) logo" width="180" height="180">
</p>

| Field | Value |
| --- | --- |
| Institution | Faculté des Sciences et Techniques de Tanger (FST Tanger) |
| University | Université Abdelmalek Essaâdi |
| Program | Cycle Ingénieur LSI |
| Academic year | 2026–2027 |
| Project | DevSLM — AI-Assisted Software Engineering with Small Language Models |

---

## Application screenshots

<table>
  <tr>
    <td width="50%">
      <img src="assets/screenshots/welcome.png" alt="DevSLM welcome screen with local-first onboarding" width="100%"><br>
      <sub><strong>Welcome</strong> — first-launch local-first onboarding entry point.</sub>
    </td>
    <td width="50%">
      <img src="assets/screenshots/dashboard.png" alt="DevSLM dashboard with workspace metrics, specialist agents and system status" width="100%"><br>
      <sub><strong>Dashboard</strong> — workspace health, specialist agents and runtime status.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="assets/screenshots/code-analysis.png" alt="DevSLM Code Analysis screen with repository files, static analysis and AI review" width="100%"><br>
      <sub><strong>Code Analysis</strong> — repository browser, static analysis and streaming AI review.</sub>
    </td>
    <td width="50%">
      <img src="assets/screenshots/tests.png" alt="DevSLM Tests screen with generated test suite, coverage, run gate and live log" width="100%"><br>
      <sub><strong>Tests</strong> — generated suites, sandbox execution, coverage and live logs.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="assets/screenshots/devops.png" alt="DevSLM DevOps screen with CI pipeline, step output, automated debugging and environments" width="100%"><br>
      <sub><strong>DevOps</strong> — CI pipeline, failure diagnosis and environment promotion.</sub>
    </td>
    <td width="50%">
      <img src="assets/screenshots/security.png" alt="DevSLM Security screen with repository findings, safeguards, approvals and audit log" width="100%"><br>
      <sub><strong>Security</strong> — repository findings, safeguards, approvals and audit log.</sub>
    </td>
  </tr>
</table>

---

## 1. Introduction

Modern software engineering workflows increasingly rely on language-model assistance for code review, test generation, debugging, completion and documentation. Large models deliver strong quality but introduce latency, memory, cost and privacy constraints when deployed on developer laptops or inside local environments. DevSLM addresses this trade-off through a complete, reproducible engineering stack built around small, task-specialized language models.

The project pursues three complementary objectives:

1. **Research and model engineering** — construct a reproducible six-task benchmark, train task-specialized SFT v3 models, quantify the quality and resource impact of quantization, and establish a CPU deployment profile.
2. **Platform engineering** — deliver a real application that routes user tasks to the selected models, orchestrates specialist agents, exposes MCP tools, isolates generated-code execution and integrates with GitHub and CI/CD.
3. **Usable product experience** — provide a coherent dark-interface workspace that exposes model activity, quality signals, security controls, benchmarking evidence and deployment status to the user.

### Research questions

- **RQ1 — Quality preservation.** Can a compact, quantized two-model profile preserve the quality of FP16 reference models across six software engineering tasks?
- **RQ2 — CPU feasibility.** What latency, memory footprint and compute cost does the delivered Q4_K_M profile achieve on CPU-only hardware?
- **RQ3 — Integration.** How can these models be integrated into a secure, observable and testable multi-user application workflow?

### Summary of contributions

| Dimension | Delivered contribution |
| --- | --- |
| **SLM benchmark** | Six tasks, 670 examples, shared prompts, private tests and isolated execution-based evaluation. |
| **SFT v3** | 3,872 training and 298 validation examples across six tasks; Unsloth LoRA/QLoRA training on Kaggle T4; leakage-controlled dataset construction. |
| **Quantization** | Full 670-example FP16, Q4_K_M and Q8_0 evaluation; verified Q4_K_M GGUF package; Q8_0 documented as a quality/size reference. |
| **CPU deployment** | Two-model Q4_K_M profile: Qwen2.5-Coder-3B base and Qwen2.5-Coder-1.5B SFT v3, served through Ollama and an inference gateway. |
| **Platform** | FastAPI backend, PostgreSQL persistence, inference gateway, six specialist agents, LangGraph workflow, MCP gateway and sandboxed execution. |
| **Security and DevOps** | Six-stage tool-call security pipeline, approval queue, audit trail, GitHub Actions integration, CI diagnosis and deployment promotion flow. |
| **Frontend** | React/Vite/TypeScript workspace with ten route-level screens, shared dark design system, streaming updates and Playwright coverage. |

---

## 2. Team and responsibility matrix

| Contributor | Role | Primary responsibility | Main deliverables | Module documentation |
| --- | --- | --- | --- | --- |
| **FAIK Marouane**<br>`@Marouanof` | Project Lead & SLM Engineer | SLM engineering: benchmark, SFT v3, quantization, CPU deployment, security evaluation and routing | Benchmark harness, SFT v3 experiments, quantization study, CPU profile, security evaluation, model routing and public SLM report | [`slm-engineering/SLM_README.md`](slm-engineering/SLM_README.md) · [`slm-engineering/01_benchmark/current/`](slm-engineering/01_benchmark/current/README.md) |
| **IBRAHIM ZARIOUH**<br>`@ibrahimz-dev` | Software Architect, Backend & DevSecOps Engineer | Backend, platform integration and DevSecOps | FastAPI API, inference gateway integration, agents and workflows, MCP gateway, security pipeline, sandbox, CI/CD, deployment assistance and platform documentation | [`backend/PLATFORM_README.md`](backend/PLATFORM_README.md) |
| **OUALLALI Mohammed Amine**<br>`@mohamed-amine-dev` | Frontend & UI/UX Engineer | Frontend engineering and user experience | React/Vite/TypeScript application, screen composition, dark design system, API/SSE client layer and Playwright interface coverage | [`frontend/README.md`](frontend/README.md) |

Each module report (`slm-engineering/SLM_README.md`, `backend/PLATFORM_README.md` and `frontend/README.md`) opens with an explicit ownership block naming its author, role, module scope and academic context.

The three modules share one integration boundary: the frontend calls the authenticated backend over REST and server-sent events, the backend sends task hints to the inference gateway over the `/v1/*` contract, and the gateway resolves each task to the appropriate Q4_K_M Ollama tag.

---

## 3. System architecture

```mermaid
flowchart TB
    U[User / Browser] --> FE[Frontend<br/>React · Vite · TypeScript]
    FE -->|REST + SSE| BE[Backend API<br/>FastAPI]
    BE --> DB[(PostgreSQL)]
    BE --> AG[Agent workflows<br/>LangGraph]
    AG --> SEC[Security pipeline<br/>validation · allowlist · approval · output filter · audit]
    BE --> MCP[MCP gateway<br/>JSON-RPC 2.0]
    MCP --> SEC
    SEC --> SB[Isolated sandbox<br/>pytest + coverage]
    BE -->|/v1 contract| GW[Inference gateway<br/>routing · RAM guard · telemetry]
    GW --> OL[Ollama runtime<br/>CPU · Q4_K_M GGUF]
    OL --> M3[Qwen2.5-Coder-3B base]
    OL --> M15[Qwen2.5-Coder-1.5B SFT v3]
    GH[GitHub Actions / Webhooks] --> BE
```

### Architectural components

| Component | Responsibility | Directory |
| --- | --- | --- |
| **Frontend** | Ten route-level screens, local-session authentication, repository selection, streaming AI review/agent/CI views and security controls. | [`frontend/`](frontend/) |
| **Backend API** | Authentication, repositories, metrics, analysis, completion, tests, quality, evaluation, security, CI, deployment and settings routes. | [`backend/api/`](backend/api/) |
| **Agent layer** | Six specialist agents, seven-node workflow graph, bounded autonomy budgets, trajectory persistence and task-to-model routing. | [`backend/agents/`](backend/agents/) |
| **Inference gateway** | OpenAI-compatible streaming and non-streaming generation, task routing, model aliases, request guards and usage/latency telemetry. | [`inference-gateway/`](inference-gateway/) |
| **Model runtime** | Ollama serving the packaged Q4_K_M GGUF tags on CPU. | Model archive outside Git |
| **Security pipeline** | Input validation, tool allowlist, human approval, sandbox execution, output redaction and audit logging. | [`backend/security/`](backend/security/) |
| **Sandbox** | Isolated Docker execution for generated tests and supported tools with network access disabled. | [`backend/sandbox/`](backend/sandbox/) |
| **MCP gateway** | JSON-RPC 2.0 tool gateway over Streamable HTTP and stdio, plus legacy convenience routes. | [`backend/mcp/`](backend/mcp/) |
| **Persistence** | PostgreSQL through SQLModel, including local auth, repositories, runs, findings, approvals and audit records. | [`backend/db/`](backend/db/) |
| **CI/CD integration** | GitHub Actions workflow, signed webhooks, deployment promotion and environment health checks. | [`.github/workflows/devslm.yml`](.github/workflows/devslm.yml) |

### Engineering stack

<p align="center">
  <img src="assets/devslm-tech-stack.svg" alt="DevSLM engineering stack: Python, FastAPI, LangGraph, React, TypeScript, Docker, Ollama and GitHub Actions" width="100%">
</p>

### Request flow

1. The user selects an active repository and launches an action from the frontend.
2. The frontend sends a JWT-authenticated REST request or opens an SSE stream against the backend.
3. The backend maps the operation to a canonical task and forwards an `X-DevSLM-Task` hint to the inference gateway.
4. The gateway resolves the model tag, applies generation options and guards, streams or returns the result, and reports token, latency and time-to-first-token telemetry.
5. Tool calls pass through the security pipeline; tests and supported tools execute inside the isolated sandbox.
6. Results, trajectories, findings, approvals and audit entries are persisted in PostgreSQL and reflected in the interface.

---

## 4. SLM research and engineering

### 4.1 Evaluation protocol

The benchmark evaluates six tasks with shared prompts, private tests, hidden references and isolated execution. All GPU training and evaluation ran on Kaggle T4; local work covered data preparation, aggregation, sandbox replay and reporting.

| Task | Benchmark source | Examples | Primary metric |
| --- | --- | ---: | --- |
| `code_generation` | HumanEval+ | 242 | pass@1 (execution) |
| `code_refactoring` | MBPP+ | 60 | pass@1 (behaviour preserved) |
| `unit_test_generation` | MBPP+ | 85 | valid suite + mutation kill all |
| `code_explanation` | CodeXGLUE code-to-text | 100 | ROUGE-L |
| `bug_detection` | CodeXGLUE defect detection | 100 | F1 |
| `code_completion` | CodeXGLUE code completion | 83 | exact match |
| **Total** |  | **670** |  |

Execution-based tasks are scored inside a fresh isolated subprocess with resource limits, a wall-clock timeout and a static pre-check. Unit-test suites must pass against the canonical solution and are then evaluated against stored mutants.

### 4.2 SFT v3 dataset and training

The SFT v3 dataset covers all six tasks with balanced validation coverage:

| Task | Training examples | Validation examples |
| --- | ---: | ---: |
| `code_generation` | 736 | 49 |
| `code_explanation` | 1,200 | 50 |
| `bug_detection` | 1,200 | 50 |
| `code_refactoring` | 236 | 49 |
| `unit_test_generation` | 250 | 50 |
| `code_completion` | 250 | 50 |
| **Total** | **3,872** | **298** |

Key methodological controls:

- deterministic dataset construction with seed `42`;
- exact-match leakage audit against benchmark inputs and private references, with zero exact overlaps;
- exclusion of benchmark IDs from MBPP training pools;
- tokenizer-level filtering of examples longer than 2,048 tokens before training (3,870 of 3,872 training rows retained for the Qwen adapter);
- LoRA/QLoRA training with Unsloth on Kaggle T4;
- selected adapter checkpoint: `checkpoint-968` for the Qwen2.5-Coder-1.5B SFT v3 profile.

The curated notebook sources are in [`slm-engineering/01_benchmark/current/notebooks/`](slm-engineering/01_benchmark/current/notebooks/), and the dataset construction record is in [`sft_v3_data_card.md`](slm-engineering/01_benchmark/current/sft_v3_data_card.md). Datasets, weights, adapters and raw generations remain outside the public repository.

### 4.3 Delivered deployment profile

The CPU deployment profile is a two-model Q4_K_M architecture:

| Task | Delivered model | Quantization | GGUF role |
| --- | --- | --- | --- |
| `code_generation` | Qwen2.5-Coder-3B base | Q4_K_M | `slm-qwen3-base:q4_k_m` |
| `bug_detection` | Qwen2.5-Coder-3B base | Q4_K_M | `slm-qwen3-base:q4_k_m` |
| `code_completion` | Qwen2.5-Coder-3B base | Q4_K_M | `slm-qwen3-base:q4_k_m` |
| `code_refactoring` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M | `slm-qwen15-sft-v3:q4_k_m` |
| `code_explanation` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M | `slm-qwen15-sft-v3:q4_k_m` |
| `unit_test_generation` | Qwen2.5-Coder-1.5B SFT v3 | Q4_K_M | `slm-qwen15-sft-v3:q4_k_m` |

**Quantization definitions:**

- **Q4_K_M** — 4-bit K-quantization; selected for CPU deployment because it balances quality, memory footprint and throughput.
- **Q8_0** — 8-bit quantization; evaluated on the same routing split as a higher-precision quality and size reference.

The Q4_K_M package contains the official Qwen2.5-Coder-3B-Instruct Q4_K_M GGUF (1.960 GiB) and the project-built Qwen2.5-Coder-1.5B SFT v3 checkpoint-968 Q4_K_M GGUF (0.918 GiB), with manifest and SHA-256 verification documented in [`slm-engineering/01_benchmark/current/quantization/README.md`](slm-engineering/01_benchmark/current/quantization/README.md).

### 4.4 Quantization evaluation: FP16 vs Q4_K_M

The complete 670-example evaluation compared FP16 and Q4_K_M on the same routed tasks, prompts, private tests and sandbox. Both completed all examples with **zero errors** and **zero truncated inputs**.

| Task | Metric | FP16 | Q4_K_M | Absolute gap vs FP16 |
| --- | --- | ---: | ---: | ---: |
| `code_generation` | pass@1 | 0.7438 | 0.7355 | 0.0083 |
| `bug_detection` | F1 | 0.5470 | 0.5614 | 0.0144 |
| `code_completion` | exact match | 0.3253 | 0.3012 | 0.0241 |
| `code_refactoring` | pass@1 | 0.9833 | 0.9833 | 0.0000 |
| `code_explanation` | ROUGE-L | 0.2092 | 0.2123 | 0.0031 |
| `unit_test_generation` | valid + kill all | 0.4824 | 0.5059 | 0.0235 |

> **Quality preservation result.** The maximum absolute gap between FP16 and Q4_K_M is **0.0241**. Bug detection, code explanation and unit-test generation improve slightly with Q4_K_M in this evaluation, refactoring is unchanged, and all differences remain small relative to the FP16 reference.

### 4.5 Q8_0 quality and size reference

Q8_0 was evaluated on the same 670-example routing split as a quality and size reference. The reference run completed **670/670 examples with zero errors** and provides a useful upper-precision comparison:

| Reference metric | Observation |
| --- | --- |
| Evaluation coverage | 670/670 examples, 0 errors |
| Quality | Close to FP16 on most primary metrics; unit-test valid-suite rate 0.5176 vs 0.5647 for Q4_K_M |
| Model footprint | 1.67–1.72× larger than the Q4_K_M files |
| T4 token throughput | 20–27% lower than Q4_K_M |
| Role in deployment | Quality/size reference; Q4_K_M is the delivered CPU profile |

The complete comparison is in [`quantized_report.md`](slm-engineering/01_benchmark/current/quantization/quantized_report.md).

### 4.6 CPU performance, memory and compute cost

The repeated CPU campaign ran on the CPU-only laptop target with two models, two prompts and three repeats per model/prompt, generating 64 tokens per request sequentially. Cost is compute time at `$0.35/hour`, including cold-start loading.

| Model profile | Warm TTFT p50 | TTFT p95 | Total p50 | Total p95 | Throughput p50 | Peak server RSS | Minimum free RAM | Compute cost / 1k tasks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen 1.5B SFT v3 Q4_K_M | 2.28 s | 6.66 s | 7.42 s | 13.04 s | 7.55 tok/s | 1.14 GiB | 9.41 GiB | $0.72 |
| Qwen 3B base Q4_K_M | 2.29 s | 10.11 s | 15.81 s | 23.08 s | 5.07 tok/s | 2.06 GiB | 8.68 GiB | $1.54 |

The two-model design matches task latency to model capacity: the 1.5B SFT model handles refactoring, explanation and unit-test generation with lower compute cost, while the 3B base model handles generation, completion and bug detection. The measured profile confirms that the complete deployment fits comfortably within the memory envelope of the CPU target.

### 4.7 Targeted pass@k and quality assessment

On Kaggle T4 with `n = 5`, `k = 5`, `temperature = 0.2`, `top_p = 0.95` and `top_k = 40`:

| Task | Model profile | Examples | Greedy pass@1 | Sampled pass@1 | pass@5 | Solved |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `code_generation` | Qwen 3B base Q4_K_M | 242 | 0.7397 | 0.7322 | 0.7893 | 191/242 |
| `code_refactoring` | Qwen 1.5B SFT v3 Q4_K_M | 60 | 0.9833 | 0.9833 | 0.9833 | 59/60 |

The campaign completed 1,510/1,510 samples with zero generation errors in approximately 47 minutes on T4.

Complementary quality and safety evaluations include AST and Ruff profiles of the Q4 outputs, unit-test line and branch coverage, an extended static output scan, a 10-prompt adversarial smoke test, a threat model and an error-rate proxy. These analyses inform the platform's security architecture and confirm the value of pairing model-level evaluation with execution isolation, tool allowlists, approval gates, output redaction and audit logging.

---

## 5. Backend, agents and DevSecOps platform

### 5.1 Backend API and local-first security

The backend is a FastAPI application backed by PostgreSQL through SQLModel. It provides authenticated REST and SSE routes for:

- authentication, onboarding, recovery keys and local session management;
- repositories, pull requests, files, branches and diffs;
- dashboard metrics, agent status, runtime profiles and system status;
- code analysis, completion, AI review and persisted review history;
- test generation, execution, coverage and test commits;
- quality, security, evaluation and benchmark data;
- CI runs, step logs, failure diagnosis, deployments and environments;
- MCP tools and administrative settings.

Authentication is local-first: the first launch creates a password or PIN stored with bcrypt, generates a single-use recovery key, and protects API routes with JWT sessions. GitHub credentials can be configured through the environment or connected at runtime; runtime credentials are encrypted with Fernet using a key derived from `JWT_SECRET`.

### 5.2 Multi-agent orchestration

The platform exposes six specialist agents: Code Review, Test Generation, Debugging, Documentation, Refactor and DevOps. Each agent has a declared tool allowlist and task-to-model routing.

The LangGraph workflow executes seven nodes:

```text
START → plan → analyze → code → test → review ─┬─► code   (conditional fix loop)
                                              └─► deploy → monitor → END
```

Workflow engineering includes:

- a bounded review-to-code fix loop controlled by a configurable maximum iteration count;
- a ReAct-style tool loop with allowlisted tool calls executed through the security pipeline;
- autonomy budgets for steps, tokens, cost and wall-clock time;
- context compression for PR diffs with a configurable token budget;
- persisted trajectories, node transitions and streamed progress for the UI.

### 5.3 Inference gateway

The inference gateway speaks the internal `/v1/*` contract consumed by the backend:

| Endpoint | Purpose |
| --- | --- |
| `POST /v1/chat/completions` | Streaming or non-streaming generation with task-based routing. |
| `GET /v1/models` | Known models, readiness state, quantization and context window. |
| `GET /v1/runtime` | Live runtime profile: default model, quantization, context, decoding policy and guards. |
| `GET /v1/gpu/stats` | CPU/GPU statistics exposed by the runtime guard. |
| `GET /health` | Gateway health and available memory. |

Generation follows a deterministic policy (`temperature=0`, `top_k=1`, `seed=42`) with an 8,192-token context window, configurable token ceiling, configurable thread count, a free-RAM overload guard and a single-flight generation queue. Responses include prompt/completion token counts, latency and time-to-first-token metrics.

### 5.4 Security pipeline and MCP

Every agent and MCP tool call goes through six ordered stages:

1. **Input validation** — blocks malicious input patterns and prompt-injection indicators.
2. **Tool allowlist** — restricts each agent and MCP identity to its permitted tools.
3. **Human-in-the-loop approval** — queues destructive operations for explicit approval.
4. **Sandboxed execution** — runs supported tools and tests in an isolated container with networking disabled.
5. **Output filtering** — detects and redacts secret-like values before results are returned.
6. **Audit logging** — records tool activity, blocked inputs, redactions, approvals and safeguard changes.

The MCP server implements JSON-RPC 2.0 over Streamable HTTP at `/mcp` and provides a stdio transport, with MCP tools executed through the same secure pipeline. External clients use a scoped `mcp-client` identity; agent attribution can be supplied through the `X-DevSLM-Agent` header.

### 5.5 CI/CD and DevOps integration

The GitHub Actions workflow in [`.github/workflows/devslm.yml`](.github/workflows/devslm.yml) is triggered manually with `workflow_dispatch`, so the public repository does not depend on hosted backend credentials for every commit:

- **Scan mode (default):** authenticate to DevSLM, run the quality and dependency scan, and execute the red-team harness.
- **Review mode (`mode=review` with a PR number):** authenticate to DevSLM, run AI code review, generate and sandbox-run tests for changed Python files, run quality and dependency scans, and publish one consolidated PR comment.
- **Deployment assistance:** promotion requests enter the approval queue; environment health checks use configurable staging, canary and production URLs.
- **CI diagnosis:** failed GitHub Actions runs expose step logs and can trigger automated root-cause diagnosis that streams back to the DevOps screen.

The workflow supports `DEVSLM_API_TOKEN` or `DEVSLM_ADMIN_EMAIL` + `DEVSLM_ADMIN_PASSWORD` authentication and, in review mode, uses GitHub's built-in `GITHUB_TOKEN` with pull-request write permission for comments.

---

## 6. Frontend engineering

### 6.1 Technology stack

| Layer | Technology |
| --- | --- |
| UI framework | React 18 |
| Language | TypeScript 5 |
| Build tool | Vite 5 |
| Styling | Tailwind CSS 3 with custom dark tokens |
| Routing | React Router 6 |
| Server state | TanStack Query 5 |
| Client state | Zustand 5 with persisted active repository |
| Code editor | Monaco Editor React |
| Charts | Recharts |
| End-to-end tests | Playwright 1.49 |

### 6.2 Application screens

| Route | Screen | Responsibilities |
| --- | --- | --- |
| `/onboarding` | Onboarding | First-launch welcome, password/PIN setup, recovery key, optional GitHub connection and readiness confirmation. |
| `/unlock` | Unlock | Local workspace unlock, recovery-key flow and local credential reset. |
| `/dashboard` | Dashboard | Workspace health, delivery metrics, agent activity, quality signals and runtime status. |
| `/code` | Code Analysis | Repository tree, file viewing, PR diff review, static analysis, streaming AI review, review history and code completion. |
| `/agents` | AI Agents | Specialist agent chat, streamed responses, persisted threads, slash shortcuts, stop control and live workflow visualisation. |
| `/tests` | Tests | Unit, integration, API and regression suites; generation, sandboxed execution, live logs, coverage and commit actions. |
| `/benchmark` | Benchmark | Offline SLM study results, routing summary, model comparisons, live runtime profile and prompt registry. |
| `/devops` | DevOps | CI runs, pipeline stepper, streamed logs, automated failure diagnosis, environment promotion and deployment history. |
| `/security` | Security | Security overview, findings, safeguard toggles, live threats, approval queue and audit log. |
| `/settings` | Settings | Local security management, recovery-key regeneration, repository connections and GitHub connection state. |

### 6.3 Design system and frontend architecture

- **Dark-first visual language:** layered neutral surfaces, lavender primary accent, semantic status colors and restrained gradients.
- **Typography:** Inter for interface text and JetBrains Mono for code and metrics.
- **Shared component library:** buttons, cards, KPI tiles, tabs, toggles, modals, toasts, skeletons, empty/error states, error boundary, page headers, workflow panel and onboarding primitives.
- **Responsive shell:** collapsible sidebar with persisted state, top bar, toast provider and route-level error boundary.
- **Accessible interaction patterns:** keyboard navigation for repository and agent lists, focusable controls, semantic labels and clear loading/error feedback.
- **Data layer:** typed API client with JWT propagation, automatic 401 session invalidation, structured API error parsing, GET `EventSource` streams and POST stream consumption.
- **URL state:** deep-linkable test tabs, files and pull requests, plus persisted active repository and selected agent.

### 6.4 End-to-end test coverage

The frontend Playwright suite contains eleven specification files covering route loading, dashboard, code analysis and completion, agent chat and controls, workflow streaming, persisted agent history, test statistics, benchmark presentation, DevOps, security and screen capture. Authentication-aware specs consume `E2E_AUTH_TOKEN`; the dashboard login spec consumes `E2E_PIN`. The suite runs against the full Compose stack at `http://localhost:3000`.

---

## 7. Integration and validation

### 7.1 Model-to-application integration

The delivered system connects the SLM research outputs to the application through an explicit inference contract:

- frontend selects a workflow, agent or analysis action;
- backend maps it to one of the six canonical tasks and sends the task hint to the gateway;
- gateway resolves the task to `slm-qwen3-base:q4_k_m` or `slm-qwen15-sft-v3:q4_k_m`;
- Ollama serves the Q4_K_M GGUF model;
- gateway emits token usage, latency and TTFT telemetry back through the backend to the interface;
- benchmark views expose the offline study and the live runtime profile side by side.

The two model tags are declared in the gateway routing table and mirrored in the backend routing table, keeping the UI display, request routing and runtime profile consistent.

### 7.2 Validation matrix

| Validation layer | Tooling / command | Scope |
| --- | --- | --- |
| Backend unit and API tests | `cd backend && python -m pytest -q` | API routes, auth, agents, graph, MCP, security, sandbox, filters, settings and CI integration. |
| Backend static checks | `cd backend && python -m ruff check .` | Lint rules configured in `backend/pyproject.toml`. |
| Frontend type safety | `cd frontend && npm run typecheck` | TypeScript compilation without emit. |
| Frontend production build | `cd frontend && npm run build` | TypeScript project build followed by Vite bundle. |
| End-to-end interface tests | `cd frontend && npm run e2e` | Playwright suite against the running stack. |
| Service health | `/api/health`, `/v1/models`, `/v1/runtime`, `/health` | Backend and inference gateway liveness and runtime profile. |
| SLM benchmark replay | `slm-engineering/01_benchmark/harness/scripts/compare_runs.py` | Local replay of saved outputs. |
| SLM execution sandbox | `slm-engineering/01_benchmark/harness/scripts/sandbox_runner.py` | Isolated replay of generated programs and tests. |
| Full stack | `docker compose up --build` | PostgreSQL, sandbox image, Ollama, gateway, backend and frontend. |

### 7.3 Reproducibility and data governance

- **Datasets, weights, adapters and raw generations** are excluded from the public repository and stored in private Kaggle or local archives.
- **Public reports and notebooks** are maintained under [`slm-engineering/01_benchmark/current/`](slm-engineering/01_benchmark/current/README.md).
- **Model packages** are accompanied by manifests and SHA-256 checksums.
- **Environment configuration** is documented in `.env.example`; secrets remain in local `.env` files or encrypted runtime settings.
- **Deployment** is orchestrated through Docker Compose with health-checked PostgreSQL, inference gateway, backend, frontend and sandbox image.
- **Documentation** is split by contributor module and linked from this global report.

---

## 8. Project outcomes

| Area | Outcome |
| --- | --- |
| **Evaluation scale** | Six software engineering tasks, 670 execution-based examples. |
| **Quantization quality** | Q4_K_M within an absolute gap of 0.0241 of FP16 at maximum; 670/670 examples completed with zero errors. |
| **Reference evaluation** | Q8_0 evaluated on the same 670-example routing split as a quality/size reference. |
| **SFT v3 dataset** | 3,872 training and 298 validation examples; six tasks; exact-overlap leakage audit with zero overlaps. |
| **CPU deployment** | Two Q4_K_M models; warm TTFT p50 ≈ 2.3 s; peak RSS 1.14 / 2.06 GiB; compute cost $0.72 / $1.54 per 1,000 tasks. |
| **Platform** | Six specialist agents, seven-node LangGraph workflow, MCP gateway, six-stage security pipeline and sandboxed pytest execution. |
| **Frontend** | Ten route-level screens, shared dark design system, streaming AI review/agent/CI updates and eleven Playwright spec files. |
| **DevOps** | Automated PR review and test workflow, quality/dependency scans, CI failure diagnosis, deployment approvals and environment health. |
| **Documentation** | Three contributor READMEs, platform and frontend guides, SLM research index and this global report. |

---

## 9. Conclusion

DevSLM demonstrates that a compact, task-routed Q4_K_M small language model deployment can deliver reproducible software engineering assistance on CPU-only hardware while preserving FP16-level quality within narrow absolute margins. The SFT v3 study provides a controlled dataset and evaluation methodology, the quantization campaign establishes Q4_K_M as the deployment profile with Q8_0 documented as a quality/size reference, and the CPU campaign quantifies practical latency, memory and compute cost.

At the platform level, the project transforms those models into a usable engineering environment: a local-first React workspace, an authenticated FastAPI backend, a deterministic inference gateway, a bounded LangGraph multi-agent workflow, an MCP tool gateway, isolated execution, a layered security pipeline and CI/CD integration. The result is a complete, documented and reproducible software engineering assistant that connects research evidence directly to product functionality.

---

## 10. Artifacts and references

### Documentation

| Document | Scope |
| --- | --- |
| [`README.md`](README.md) | This global project report. |
| [`slm-engineering/SLM_README.md`](slm-engineering/SLM_README.md) | SLM profile, benchmark results, quantization, CPU deployment and SLM deliverables. |
| [`backend/PLATFORM_README.md`](backend/PLATFORM_README.md) | Platform architecture, features, configuration, security, CI/CD and development guide. |
| [`frontend/README.md`](frontend/README.md) | Frontend stack, screens, design system, data layer and Playwright tests. |

### SLM research artifacts

| Artifact | Description |
| --- | --- |
| [`slm-engineering/01_benchmark/current/README.md`](slm-engineering/01_benchmark/current/README.md) | Index of current SLM reports and evaluation campaigns. |
| [`slm-engineering/01_benchmark/current/final_report.md`](slm-engineering/01_benchmark/current/final_report.md) | Consolidated evaluation report, tables and routing rationale. |
| [`slm-engineering/01_benchmark/current/quantization/quantized_report.md`](slm-engineering/01_benchmark/current/quantization/quantized_report.md) | FP16, Q4_K_M and Q8_0 evaluation, size and throughput analysis. |
| [`slm-engineering/01_benchmark/current/quantization/README.md`](slm-engineering/01_benchmark/current/quantization/README.md) | Quantization package, verification manifest and reproduction steps. |
| [`slm-engineering/01_benchmark/current/performance/README.md`](slm-engineering/01_benchmark/current/performance/README.md) | CPU latency, throughput, memory and compute-cost campaign. |
| [`slm-engineering/01_benchmark/current/security/security_report.md`](slm-engineering/01_benchmark/current/security/security_report.md) | Static output scan, adversarial prompt smoke test and audit summary. |
| [`slm-engineering/01_benchmark/current/sft_v3_data_card.md`](slm-engineering/01_benchmark/current/sft_v3_data_card.md) | SFT v3 dataset construction, counts and leakage controls. |
| [`slm-engineering/01_benchmark/current/passk/passk_summary.md`](slm-engineering/01_benchmark/current/passk/passk_summary.md) | Targeted pass@k results. |
| [`slm-engineering/01_benchmark/current/optimization/prompt_ab_full.md`](slm-engineering/01_benchmark/current/optimization/prompt_ab_full.md) | Full 670-example prompt/token A/B study. |

### Citation and license

```text
DevSLM Team (Marouanof, ibrahimz-dev, mohamed-amine-dev). (2026).
DevSLM: AI-Assisted Software Engineering with Small Language Models.
Global Project Report, Version 1.0.
https://github.com/Marouanof/slm-se-assistant
```

This project is distributed under the MIT License. See [`LICENSE`](LICENSE).
