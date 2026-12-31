# DevSLM Frontend

> **Module owner and author:** OUALLALI Mohammed Amine (`@mohamed-amine-dev`)<br>
> **Role:** Frontend & UI/UX Engineer<br>
> **Module:** React/Vite/TypeScript frontend, design system, data layer and Playwright coverage<br>
> **Academic context:** Cycle Ingénieur LSI — FST Tanger, Université Abdelmalek Essaâdi — 2026–2027

<p align="center">
  <img src="../assets/devslm-logo.svg" alt="DevSLM logo: terminal prompt with circuit node on a pastel gradient tile" width="64" height="64">
</p>

<p align="center">
  <img src="../assets/frontend-badges.svg" alt="React 18, TypeScript 5, Vite 5, Tailwind CSS 3, Playwright 1.49">
</p>

The web interface for the DevSLM AI software engineering platform. It is a React + TypeScript single-page application built with Vite, styled with Tailwind CSS, and backed by the FastAPI API in `../backend/`.

- Global project report: [`../README.md`](../README.md)
- Platform overview: [`../backend/PLATFORM_README.md`](../backend/PLATFORM_README.md)
- SLM engineering profile: [`../slm-engineering/SLM_README.md`](../slm-engineering/SLM_README.md)

---

## Stack

| Layer | Technology |
| --- | --- |
| UI | React 18, TypeScript 5 |
| Build tool | Vite 5 |
| Styling | Tailwind CSS 3, custom dark design tokens |
| Routing | React Router 6 |
| Server state | TanStack Query 5 |
| Client state | Zustand 5 with persisted active repository |
| Code editor | Monaco Editor React |
| Charts | Recharts |
| End-to-end tests | Playwright 1.49 |

---

## Frontend architecture

```mermaid
flowchart LR
    USER[User] --> UI[React SPA<br/>10 route-level screens]
    UI --> KIT[Shared dark UI kit<br/>components + design tokens]
    UI --> STATE[TanStack Query + Zustand<br/>server state and active repository]
    STATE -->|REST + SSE| API[FastAPI backend<br/>port 8000]
    API --> GW[Inference gateway<br/>port 8002]
    GW --> OL[Ollama runtime<br/>Q4_K_M models]
```

---

## Application screens

| Route | Screen | Main capabilities |
| --- | --- | --- |
| `/onboarding` | Onboarding | First-launch setup: welcome, local password or PIN, recovery key, optional GitHub connection and readiness check. |
| `/unlock` | Unlock | Unlock the local workspace with the configured password/PIN, recover access with the recovery key, or reset local credentials. |
| `/dashboard` | Dashboard | Workspace health, delivery statistics, agent activity, quality metrics, runtime profile and system status. |
| `/code` | Code Analysis | Repository tree, file viewer, PR diff review, static analysis, streaming AI review, review history and code completion. |
| `/agents` | AI Agents | Specialist agent chat with streamed responses, persisted history, model badges and the live multi-agent workflow panel. |
| `/tests` | Tests | Unit, integration, API and regression tabs; generate, run and commit tests; live log, coverage and persisted last-run results. |
| `/benchmark` | Benchmark | Offline SLM study results, routing summary, quality/efficiency/pass@k/security comparisons, live runtime profile and prompt registry. |
| `/devops` | DevOps | CI runs, pipeline stepper, streamed step logs, automated CI failure diagnosis, environment promotion and deployment history. |
| `/security` | Security | Security overview, findings by severity, safeguard toggles, threat monitoring, approval queue and audit log. |
| `/settings` | Settings | Local credential management, recovery key regeneration, repository connections and GitHub integration status. |

### Screen highlights

- **Route guards** in `src/App.tsx` enforce the local-first flow: first launch goes to onboarding, a locked workspace goes to unlock, incomplete onboarding returns to onboarding, and the main shell is available only to an unlocked session with completed onboarding.
- **AI Agents** supports slash shortcuts (`/review`, `/fix`, `/test`), markdown-style prose and fenced code blocks, stop/abort for active generations, saved threads per agent/repository, and a workflow tab that streams `plan → analyze → code → test → review → deploy → monitor` transitions.
- **Code Analysis** uses a custom Monaco dark theme, keyboard-friendly file navigation, PR selection, quality adapters, persisted review runs and a completion panel connected to the real inference gateway.
- **Tests** keeps tab, file and pull request selection in the URL for refresh-safe deep links; generated tests run in the backend sandbox and stream output line by line.
- **DevOps** streams CI logs over server-sent events, lets a failing run trigger automated diagnosis, and sends production promotion requests through the security approval queue.
- **Security** exposes the backend's runtime safeguard switches, live threat feed, approval decisions and audit trail.
- **Benchmark** presents the offline study alongside the live inference runtime profile and prompt version registry.

---

## Application screenshots

<table>
  <tr>
    <td width="50%">
      <img src="../assets/screenshots/welcome.png" alt="DevSLM welcome screen with local-first onboarding" width="100%"><br>
      <sub><strong>Welcome</strong> — first-launch local-first onboarding entry point.</sub>
    </td>
    <td width="50%">
      <img src="../assets/screenshots/dashboard.png" alt="DevSLM dashboard with workspace metrics, specialist agents and system status" width="100%"><br>
      <sub><strong>Dashboard</strong> — workspace health, specialist agents and runtime status.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="../assets/screenshots/code-analysis.png" alt="DevSLM Code Analysis screen with repository files, static analysis and AI review" width="100%"><br>
      <sub><strong>Code Analysis</strong> — repository browser, static analysis and streaming AI review.</sub>
    </td>
    <td width="50%">
      <img src="../assets/screenshots/tests.png" alt="DevSLM Tests screen with generated test suite, coverage, run gate and live log" width="100%"><br>
      <sub><strong>Tests</strong> — generated suites, sandbox execution, coverage and live logs.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="../assets/screenshots/devops.png" alt="DevSLM DevOps screen with CI pipeline, step output, automated debugging and environments" width="100%"><br>
      <sub><strong>DevOps</strong> — CI pipeline, failure diagnosis and environment promotion.</sub>
    </td>
    <td width="50%">
      <img src="../assets/screenshots/security.png" alt="DevSLM Security screen with repository findings, safeguards, approvals and audit log" width="100%"><br>
      <sub><strong>Security</strong> — repository findings, safeguards, approvals and audit log.</sub>
    </td>
  </tr>
</table>

---

## Design system and UI architecture

The interface is dark-only and built around layered neutral surfaces with lavender, mint, yellow and pink accents used for status, charts and highlights.

### Shared components

`src/components/` contains the reusable UI kit:

- layout: `Shell`, `Sidebar`, `Topbar`, `PageHeader`;
- controls: `Button`, `Select`, `Toggle`, `Tabs`, `Modal`, `Toast`, `Pill`;
- data display: `Card`, `Stat`, `KpiTile`, `CodeBlock`, `WorkflowPanel`;
- states: `Skeleton`, `EmptyState`, `ErrorState`, `ErrorBoundary`;
- onboarding: `OnboardingLayout`, `RecoveryKeyPanel`, `SecretInput`;
- icons and branding: `Icon`, `Logo`.

The sidebar is collapsible, remembers its state in `localStorage`, and collapses by default below desktop width. The `Shell` wraps every authenticated page with the sidebar, top bar, toast provider and an error boundary.

### Styling

- `tailwind.config.js` defines the dark surface ladder, lavender `brand` scale, semantic colors (`warn`, `danger`, `success`, `info`), typography (`Inter` and `JetBrains Mono`) and motion keyframes.
- `src/index.css` holds global tokens, scrollbar styling, grid/glow effects and page transitions.

---

## Data layer

| File | Responsibility |
| --- | --- |
| `src/api/client.ts` | Base URL resolution, authenticated `fetch` wrapper, typed `ApiError` parsing, automatic session invalidation on `401`, and `streamPost` for streaming POST responses. |
| `src/api/queries.ts` | TanStack Query hooks for metrics, repositories, agents, tests, quality, benchmarks, deployments, security and authentication; polling intervals are configurable. |
| `src/api/types.ts` | TypeScript contracts for API payloads. |
| `src/lib/auth.ts` | Local-first JWT session stored in `localStorage`, reactive auth hooks and session clearing. |
| `src/lib/sse.ts` | `EventSource` hook for GET streams such as AI review and CI logs. |
| `src/lib/diff.ts` | Unified diff parsing for the review editor. |
| `src/lib/tree.ts` | Repository tree helpers and language detection. |
| `src/lib/format.ts` | Relative time, percentages and number formatting. |
| `src/lib/useActiveRepo.ts` | Active repository resolution and loading state. |
| `src/store/useAppStore.ts` | Persisted active repository and selected agent state. |

Streamed UI updates cover AI review, agent chat, workflow runs, test execution, CI logs, benchmark/evaluation updates and security threat events. The API base URL defaults to `http://localhost:8000`.

---

## Local development

### Full stack

From the repository root, start the Docker Compose stack:

```bash
docker compose up --build
```

The frontend is served at `http://localhost:3000`. The Compose configuration also starts PostgreSQL, Ollama, the inference gateway, the backend and the sandbox image, and sets `VITE_API_BASE_URL=http://localhost:8000` for the frontend container.

### Frontend only

```bash
cd frontend
npm install
npm run dev
```

Vite listens on `0.0.0.0:3000`. The backend should be reachable at `http://localhost:8000` or at the URL configured through `VITE_API_BASE_URL`.

### Production build

```bash
cd frontend
npm install
npm run typecheck
npm run build
npm run preview
```

`npm run build` runs `tsc -b` followed by `vite build`; `npm run preview` serves the produced build on port `3000`.

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Backend base URL used by the API client. |
| `AGENTS_POLL_MS` | `10000` | Polling interval for agent status. |
| `THREATS_POLL_MS` | `5000` | Polling interval for security counts, approvals and audit entries. |
| `PIPELINE_POLL_MS` | `5000` | Polling interval for CI pipeline and deployment data. |

Polling variables can also be supplied with the `VITE_` prefix. Vite exposes variables with the `VITE_`, `AGENTS_`, `GPU_`, `THREATS_` and `PIPELINE_` prefixes through `vite.config.ts`.

### Playwright environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `E2E_BASE_URL` | `http://localhost:3000` | Base URL used by Playwright. |
| `E2E_AUTH_TOKEN` | empty | Local DevSLM JWT for authenticated specs. |
| `E2E_PIN` | empty | Local DevSLM PIN for the dashboard login spec. |

---

## End-to-end tests

The Playwright configuration uses Chromium at a `1440×900` viewport and expects the application stack to be running.

```bash
cd frontend
npm install
npx playwright install chromium
npm run e2e
```

For authenticated specs, provide a local DevSLM token and PIN in the environment:

```bash
E2E_AUTH_TOKEN="<local-devslm-jwt>" E2E_PIN="<local-pin>" npm run e2e
```

Specs cover:

| Spec | Coverage |
| --- | --- |
| `pages.spec.ts` | Route loading, root redirect and benchmark access. |
| `dashboard.spec.ts` | Statistics, agents, quality, activity and system status. |
| `code-analysis.spec.ts` | Repository explorer, static analysis, AI review history and real SLM completion. |
| `agents.spec.ts` | Agent idle behavior and streaming stop control. |
| `agents-workflow.spec.ts` | Agent metadata, workflow panel and streamed LangGraph node transitions. |
| `agents-history.spec.ts` | Persisted chat history across reloads and follow-up messages. |
| `tests.spec.ts` | Persisted test-run statistics after reload. |
| `benchmark.spec.ts` | Offline benchmark study presentation. |
| `devops.spec.ts` | Pipeline, live logs, automated debugging and environments. |
| `security.spec.ts` | Overview, scans, safeguards, threats, approvals and audit log. |
| `screenshots.spec.ts` | Captures full-page screenshots of each screen. |

---

## Repository layout

```text
frontend/
├── src/
│   ├── api/                 API client, query hooks, shared types
│   ├── components/          Shared UI kit and onboarding components
│   ├── lib/                 Auth, SSE, diff, tree, formatting and repo hooks
│   ├── screens/             Route-level pages
│   ├── store/               Zustand application state
│   ├── App.tsx              Routes and access guards
│   ├── main.tsx             Application entry point
│   └── index.css            Global styles and design tokens
├── e2e/                     Playwright end-to-end specs
├── Dockerfile               Development container (npm run dev on port 3000)
├── playwright.config.ts     Playwright configuration
├── tailwind.config.js       Theme and design tokens
├── vite.config.ts           Vite plugins, env prefixes and dev server
├── tsconfig.json            TypeScript configuration
└── package.json             Scripts and dependencies
```

---

## Related documentation

- [README.md](../README.md) — global project report.
- [backend/PLATFORM_README.md](../backend/PLATFORM_README.md) — complete platform architecture, backend, security, CI/CD and deployment guide.
- [slm-engineering/SLM_README.md](../slm-engineering/SLM_README.md) — SLM benchmark, fine-tuning, quantization and CPU deployment study.
- [LICENSE](../LICENSE) — MIT license.
