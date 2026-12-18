# DevSLM — Application Screens

Functional documentation of every screen in the DevSLM React application. This file explains **what each screen does and the job it performs** within the platform, not its visual design.

Based strictly on the existing implementation in `frontend/src`.

---

## Main Navigation Overview

DevSLM is a single-page application with one public screen (Login) and a guarded application shell that hosts the workspace. Navigation is organized into two sidebar groups, with Settings reachable only from the top bar.

```
Login (public)                → /login
─────────────────────────────────────────────
Workspace
  Dashboard                   → /dashboard
  Code Analysis               → /code
  AI Agents                   → /agents
  Tests                       → /tests
Model ops
  Benchmark                   → /benchmark
  DevOps                      → /devops
  Security                     → /security
─────────────────────────────────────────────
Settings (top bar only)       → /settings
```

- The application shell wraps every workspace screen with a persistent top bar (page title, active-repository selector, theme toggle, Settings link) and the sidebar.
- A single active repository, selected in the top bar, scopes the work of most screens. Switching it re-targets the code, tests, CI, and security screens.
- All workspace screens are protected: without a valid session the user is redirected to Login, and a rejected session is cleared automatically.
- Root (`/`) and unknown routes redirect to the Dashboard.

Platform-wide context: DevSLM is an AI software-engineering platform. Its screens cover repository code review and editing, agentic assistance, automated test generation, model benchmarking, CI/CD delivery, and safety/security governance.

---

## 1. Login

- **Screen Name:** Login — public route `/login`.
- **Purpose:** Establish the authenticated session that unlocks the rest of the platform. It exists so the platform has a single, controlled entry point.
- **Responsibilities:** Collect credentials, authenticate against the backend, store the resulting session token and user profile, and route the user into the workspace. Redirect already-authenticated users straight into the app.
- **Content:** Email and password inputs; inline authentication error messages (e.g. incorrect credentials); the product identity.
- **User Actions:** Enter email and password; submit to sign in; is automatically forwarded to the Dashboard if a session already exists.
- **Role in the Platform:** It is the gateway/authentication boundary for the whole platform. Every other screen depends on the session it creates; no repository, agent, test, or evaluation work is reachable without it.

---

## 2. Dashboard

- **Screen Name:** Dashboard — `/dashboard` (Workspace group); the default landing screen after login.
- **Purpose:** Serve as the platform home that answers "what is the state of my work right now?" and onboarding for first-time users.
- **Responsibilities:** Summarize the overall platform state across repositories, review activity, testing, and model performance; surface recent pull requests and live agent activity; present a quality snapshot; and let a new user connect their GitHub repositories for the first time.
- **Content:** Aggregate KPIs (repositories, PRs reviewed, tests generated, average inference latency); a list of recent pull requests for the active repository with their review severity; a live agent-activity list; a Pass@10 performance trend across recent evaluation runs; and a quality snapshot (coverage, vulnerabilities, complexity, maintainability).
- **User Actions:** Connect/import GitHub repositories (first-run onboarding); open a recent pull request into Code Analysis; jump to Benchmark, Tests, Code, or Security via the KPI/quality tiles; retry if repositories fail to load.
- **Role in the Platform:** It is the orientation and health-check hub — the single place that stitches together signals from every other subsystem (code, agents, tests, models, security) into one status view, and the onboarding funnel for bringing a user's real repositories into the platform.

---

## 3. Code Analysis

- **Screen Name:** Code Analysis — `/code` (Workspace group). The platform's core code-review workstation.
- **Purpose:** Let a user read, navigate, review, and edit real repository code, and run automated quality and AI-driven review over it.
- **Responsibilities:** Provide repository browsing (file tree and branch selection); display file contents and pull-request diffs; run static analysis ("scans") over real files; stream AI review findings; and allow controlled editing that is committed to an isolated branch. It also receives the selected pull request when arriving from the Dashboard.
- **Content:** A repository file tree; the active branch and an optional pull request; the selected file's contents or a side-by-side diff of a pull request; quality metrics for the selected target (coverage, complexity, maintainability, vulnerabilities); static-analysis adapter results with per-rule findings; and streamed AI review findings with severity, location, and suggested fixes.
- **User Actions:** Browse and open files; switch branch; select a pull request to review; toggle an editing (write) mode and save edits to a `devslm/edit/<file>` branch; run a static analysis scan; start an AI review and watch findings stream in; apply a suggested fix as a review comment on the pull request; open the full static-analysis report or a specific adapter's findings; and resolve unsaved-change prompts when switching files or leaving edit mode.
- **Role in the Platform:** It is the primary code-understanding and code-improvement surface. It is where AI review, static quality analysis, and hands-on editing converge on real repository content — the operational heart of "AI software engineering" in the product.

---

## 4. AI Agents

- **Screen Name:** AI Agents — `/agents` (Workspace group).
- **Purpose:** Provide direct, conversational access to DevSLM's specialized engineering agents.
- **Responsibilities:** Let the user pick an agent and hold a streaming conversation grounded in the active repository; supply repository context and available tools to the agent; persist and restore conversation history per agent/repository pair; and support stop/restart of in-flight runs.
- **Content:** The list of available agents with their underlying model; each agent's available tools; a repository-context indicator; the conversation thread (user and agent messages, with code blocks rendered separately); streaming indicators; per-message model attribution; and contract/error states for failures.
- **User Actions:** Select an agent; send messages and receive streamed replies; use quick slash commands (`/review`, `/fix`, `/test`) to steer intent; stop a running agent mid-response; start a new thread (which also clears the persisted history); retry after an error; and copy a response.
- **Role in the Platform:** It is the human-facing agent interface — the screen that turns the platform's multi-agent system into interactive assistance for reviewing, fixing, and testing code, tied to the same repository context the rest of the platform operates on.

---

## 5. Tests

- **Screen Name:** Tests — `/tests` (Workspace group).
- **Purpose:** Automate the generation, execution, and committing of tests for repository code.
- **Responsibilities:** Generate test suites for a chosen Python file (and regenerate them); run suites and report results including coverage; break tests down by type; and commit generated tests back to the repository.
- **Content:** A coverage indicator against a target threshold; summary metrics (coverage, assertions, runtime, and whether the run was sandboxed); the list of test cases grouped by type (unit, integration, API, regression) with their code; live run progress; and detailed run results including pass/fail counts and raw output.
- **User Actions:** Pick a target file; generate or regenerate tests; run all tests (streaming progress and results); switch between test types; expand a test case to view its code; commit the generated tests to the repository; and retry after a failed run.
- **Role in the Platform:** It is the automated quality-assurance arm — closing the loop between AI-generated code changes and measurable test coverage, and feeding coverage signals back into the platform's quality picture.

---

## 6. Benchmark

- **Screen Name:** Benchmark — `/benchmark` (Model ops group).
- **Purpose:** Rigorously and comparatively present the experimental evaluation of the fine-tuned SLMs on real software-engineering tasks, as packaged by the fine-tuning teams.
- **Responsibilities:** Present the offline benchmark study (source, protocol and runs); compare the available Qwen2.5-Coder SLMs (1.5B and 3B, base and fine-tuned) across the six SE tasks (code generation, completion, bug detection, explanation, refactoring and test generation); show model-performance metrics (correctness/pass@k, test pass rate, line/branch coverage, bug-detection F1, compilation success) while clearly distinguishing unmeasured metrics from zero; display inference efficiency (latency, token throughput, input/output tokens, VRAM, TTFT, host memory) across the measured environments; show optimization comparisons (base-vs-fine-tuned, FP16-vs-INT4 quantization, standard-vs-optimized prompting) and explicitly label the comparisons that were not run; and report software-engineering quality, safety and vulnerability signals.
- **Content:** Overview KPIs (models compared, SE tasks, benchmark items, study runs); the study source and run log; a primary-metric-per-task matrix across every model with best-in-task highlighting plus a per-task bar chart; pass@k, bug-detection, compilation and coverage tables; per-environment inference-efficiency tables; optimization comparison tables with metric deltas; the static AST quality profile; the static and adversarial safety scans; and the study limitations.
- **User Actions:** Review the study protocol and runs; switch between tasks and compare models on the primary metric and its chart; read the performance, efficiency, optimization, quality and safety comparisons; and export the evaluation report.
- **Role in the Platform:** It is the evidence and measurement layer — it makes the platform's model choices empirically accountable by presenting the study results exactly as measured, labelling unavailable metrics (cost, energy, context and agent ablations, hallucination rate) instead of inventing them.

---

## 7. DevOps

- **Screen Name:** DevOps — `/devops` (Model ops group).
- **Purpose:** Provide visibility and control over CI/CD pipelines and deployed environments.
- **Responsibilities:** Show GitHub Actions pipeline runs and their step-by-step progress; stream live job logs; present environment health and deployed versions; allow promotion and rollback actions (subject to approval); and configure per-repository automation.
- **Content:** A pipeline view with per-step status and progress; live step output; an environments list with health, version, and deployed URL; automation settings (auto-debug on failure); and a recent-runs table with workflow, branch, commit, and conclusion.
- **User Actions:** Select a pipeline run and a step to stream its logs; view run details and open the run on GitHub; promote or roll back an environment; toggle auto-debug for the repository; and review recent workflow runs.
- **Role in the Platform:** It is the delivery and operations layer — it connects the platform's code and AI work to the real deployment pipeline, ensuring results are shipped, observable, and recoverable.

---

## 8. Security

- **Screen Name:** Security — `/security` (Model ops group).
- **Purpose:** Govern the safety of the AI system itself and the security of the code it works on.
- **Responsibilities:** Scan repositories for security issues and secrets; monitor live AI-safety events (blocked prompts, filtered secrets, tool violations, unsafe outputs); expose and toggle the platform's safeguards; surface and resolve approvals; maintain an audit trail; and let users exercise the tool-call middleware.
- **Content:** Security counters (blocked prompts, secrets filtered, tool violations, unsafe outputs); a repository findings table by severity and location; a live threat feed with event detail; a safeguards panel (input validation, output filtering, sandbox execution, tool allowlist, human-in-the-loop, audit logging); a tool-call console; pending approvals; and the audit log.
- **User Actions:** Run a repository security scan; filter the threat feed by category; inspect individual threat events; enable or disable individual safeguards; run a tool call through the safety pipeline; approve or deny pending actions (including deployment promotions); and review recent audit entries.
- **Role in the Platform:** It is the trust, safety, and compliance layer — it keeps both the generated code and the AI agents within safe, auditable, and human-approved boundaries, which is essential for an AI platform that takes real engineering actions.

---

## 9. Settings

- **Screen Name:** Settings — `/settings`, reached from the top bar rather than the sidebar.
- **Purpose:** Centralize account, integration, and appearance configuration for the platform.
- **Responsibilities:** Manage the single admin account (including password and sign-out); manage the GitHub integration that powers all repository features; and control the application's theme preference.
- **Content:** Account details with a change-password form and sign-out; GitHub connection status (connection state, token source, masked token, scopes, webhook secret status, sync times) with connect/disconnect/sync actions; and a light/dark/system theme selector.
- **User Actions:** Change the admin password; sign out; connect a GitHub token (or disconnect/override it); sync repositories; and set the application theme.
- **Role in the Platform:** It is the configuration and integration control panel — it connects DevSLM to the user's real GitHub repositories (the source of truth every other screen depends on), secures the account, and personalizes the environment.

---

## Cross-Screen Summary

| Screen | Primary job | Feeds / depends on |
|---|---|---|
| Login | Authenticate and open a session | Gateway for all screens |
| Dashboard | Platform health overview + onboarding | Aggregates Code, Agents, Tests, Benchmark, Security |
| Code Analysis | Read, edit, and review real code | Produces reviewed code + quality findings |
| AI Agents | Conversational engineering assistance | Uses repository context; supports review/fix/test |
| Tests | Generate and run tests, report coverage | Produces tests + coverage for quality picture |
| Benchmark | Present and compare SLM benchmark results | Justifies model, quantization and prompt choices |
| DevOps | Observe and control pipelines and environments | Ships code/test results; triggers approvals |
| Security | Safety governance and code security | Governs AI actions and the codebase |
| Settings | Account, GitHub integration, theme | Enables all repository-dependent screens |

This screen set forms the complete workflow of an AI software-engineering platform: connect repositories (Settings/Dashboard), understand and improve code (Code Analysis, AI Agents), verify it (Tests), measure the models behind it (Benchmark), ship it safely (DevOps), and govern it (Security).
