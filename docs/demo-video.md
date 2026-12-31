# DevSLM — 4-Minute Demo Video (Recording Guide + Script)

Target length: **under 4 minutes** (~3:45). Scope: the main project workflow only —
Dashboard → Code Analysis → Tests → AI Agents → Security → DevOps (+ a brief Benchmark close).
**Settings and other secondary screens are intentionally excluded.**

---

## 0. Before you hit record

1. Stack is up: `docker compose up -d` (backend :8000, frontend :3000, inference gateway :8002, Ollama, Postgres).
2. Open a **fresh/incognito window** at `http://localhost:3000` → you land on the **Unlock DevSLM** screen.
3. **PIN:** `12345678`.
4. Use a **1440×900** browser window (matches the app's target layout), sidebar **expanded**.
5. Turn on the topbar repo selector (top-right, labelled `repo`) — you'll switch repos during the demo.

**Repos used (pick from the topbar `repo` dropdown):**

| Screen | Repository |
| --- | --- |
| Code Analysis, Tests, AI Agents, Dashboard | `Bzreioh/devslm-analysis-demo` |
| Security | `Bzreioh/devslm-security-demo` |
| DevOps | `Bzreioh/devslm-deploy-demo` |

> Tip: pre-select the repo **before** showing each screen so no dropdown is open on camera.

---

## 1. Shot list — exact steps & actions

### 1. Unlock — 0:00 → 0:15
- Start on the **Unlock DevSLM** screen.
- Type the PIN `12345678` in **Local PIN**, click **Unlock**.
- It opens on the **Dashboard**.

### 2. Dashboard — 0:15 → 0:45
- Stay on the Dashboard. Slowly move the cursor across:
  - **Statistics strip** — Connected repositories, Code reviews, Tests generated, Issues detected, Successful test runs, Avg inference latency.
  - **Agents** card (6 specialist agents + live status).
  - **Quality Overview** (coverage, vulnerabilities, complexity, maintainability).
  - **System Status** (Backend, Model runtime, GitHub, Active repository).
- Optional: click **Refresh** once.
- Do **not** open Settings.

### 3. Code Analysis — 0:45 → 1:35  (repo: `devslm-analysis-demo`)
- Sidebar → **Code Analysis**.
- In **Files**, click **`messy.py`** (it opens in the editor with real content).
- Click **Run scan**. Wait for **"Analyzed …"** and the six adapters to appear
  (`python-static`, `ruff`, `semgrep`, `secret-pattern`, `sonarqube`, `supply-chain`).
- Scroll to the **AI review** findings — point out severity, `path:line`, and the **suggested fix**.
- Briefly scroll the **Review history** table (model, findings, severity, tokens, duration).

### 4. Tests — 1:35 → 2:05  (repo: `devslm-analysis-demo`)
- Sidebar → **Tests**.
- Point at **Coverage** (`41% lines covered · measured by the sandbox`).
- Point at the **Test suites** list (real generated unit tests).
- Click **Run all** (top-right). Wait for the **Run gate** / **Live log** to finish.
- Point at the gate result: `3 passed / 1 failed`, assertions, runtime, `docker sandbox`.

### 5. AI Agents — 2:05 → 2:45  (repo: `devslm-analysis-demo`)
- Sidebar → **AI Agents** (tab **Specialist Agents**).
- Show the existing **Code Review** exchange (the `add_to_cart` answer).
  - Optional live send: type **"Summarize the main risk in messy.py"** → **Send**, let a few tokens stream, then **Stop**.
- Click the **Multi-Agent Workflow** tab — show the graph
  (plan → analyze → code → test → review → deploy → monitor) and the launcher + **Recent workflow runs**.
  - Do **not** click **Run workflow** on camera (it runs real CPU inference for several minutes).

### 6. Security — 2:45 → 3:25  (repo: `devslm-security-demo` — switch first!)
- Sidebar → **Security**. Confirm the topbar shows `Bzreioh/devslm-security-demo`.
- Point at the four KPIs (Threats Detected, Blocked Requests, Secrets Detected, Pending Approvals).
- In **Repository Security Scan**, click **Scan Repository**; wait for the **"Scanned N files"** toast/status.
- Point at real findings: `app.py` — `secret-pattern/aws_access_key` (critical), `python-static/dangerous-call` (`eval`), `shell=True`.
- Point at **Security Safeguards** (`6 / 6 enforceable policies active`).
- Point at **Threat Monitoring** (live blocked `instruction_override` events).
- Point at **Pending Approvals** and the **Audit Log**.

### 7. DevOps — 3:25 → 3:50  (repo: `devslm-deploy-demo` — switch first!)
- Sidebar → **DevOps**. Confirm the topbar shows `Bzreioh/devslm-deploy-demo`.
- Show the **Pipeline** stepper for the real GitHub Actions run (branch + commit SHA).
- Click the **failed** step (`deploy / Run actions/configure-pages@v5`); the **Step output** streams the live GitHub log (contains `Get Pages site failed` / `##[error]`).
- Point at **Environments** (staging, canary, production).
- Point at **Automated debugging** (Diagnose failure / Re-run pipeline) — describe, don't run.

### 8. Benchmark + close — 3:50 → 4:00  (repo: `devslm-analysis-demo`)
- Sidebar → **Benchmark**.
- Point at the **Routing** card (quality-optimal vs CPU deployment routing) and the **Performance** tab.
- Deliver the closing line.

---

## 2. Presentation script (natural, ~3:45)

> Read the narration in a calm, confident pace. Bracketed items are on-screen actions — don't read them aloud.

**[On the Unlock screen]**

"Hi Professor, I hope you're doing well. Today, I'd like to present our DevSec platform — **DevSLM**. It's a local-first, offline AI engineering workspace that brings code review, testing, security and deployment together behind a single login, all running on your own machine. I'll unlock it with our local PIN."

**[Type `12345678`, click Unlock]**

**[Dashboard]**

"This is the Dashboard — the control room. Across the top are six live metrics: connected repositories, code reviews, tests generated, issues detected, successful test runs, and average inference latency — around forty-five seconds per call on CPU. Below, the six specialised agents and their status, a real quality snapshot with **41%** coverage and a maintainability grade, and the system status showing the backend, the model runtime and the active repository. Everything here is real data from the backend, not placeholders."

**[Code Analysis → open messy.py]**

"Let's start the workflow on a real repository. In **Code Analysis**, I open a file — `messy.py`, which contains a genuine bug and some lint issues — and read it in the editor. Now I run a static scan."

**[Click Run scan]**

"The platform runs six real analysers — Python static analysis, Ruff, Semgrep, a secret scanner, SonarQube and a supply-chain check — and reports what each one found. Below that, the **AI review** gives concrete findings with severity, the exact file and line, and a suggested fix. The **review history** keeps every run with its model, token count and duration."

**[Tests]**

"Next, **Tests**. Coverage for this file is forty-one percent, measured inside the sandbox, and the suite lists real generated unit tests. I'll run them."

**[Click Run all]**

"The run gate shows the result: three passed and one failed — which is exactly the planted bug — with the assertion count, runtime, and the isolated Docker sandbox that executed them. Tests really run in a container, never on the host."

**[AI Agents]**

"All of this is driven by our agents. In **AI Agents**, I can talk to a specialist directly — here the Code Review agent correctly identified the mutable-default-argument bug in `add_to_cart`. And under **Multi-Agent Workflow**, the same agents run end-to-end as a LangGraph pipeline: plan, analyse, code, test, review, deploy and monitor, with each node mapped to a real agent."

**[Security — switch repo to `devslm-security-demo`, then Scan Repository]**

"Because this is a **DevSec** platform, security is built into every step. The **Security** screen shows threats detected, blocked requests, secrets and pending approvals. Let me scan a repository."

**[Click Scan Repository]**

"It finds real issues — a hard-coded AWS access key and a dangerous `eval` call, each with file and line. On the right, six runtime safeguards enforce policy: input validation, output filtering, secret detection, sandboxed execution, a tool allowlist, and human-in-the-loop approval for destructive actions. The **threat monitor** streams blocked prompt-injection attempts in real time, and every action is written to the **audit log**."

**[DevOps — switch repo to `devslm-deploy-demo`, click the failed step]**

"Finally, **DevOps** closes the loop. This is a real failing GitHub Actions run — the stepper shows exactly which step failed, and selecting it streams the live log straight from GitHub. The **Environments** panel tracks staging, canary and production, and when a pipeline fails, the Debugging agent can diagnose it automatically and propose a fix."

**[Benchmark, then close]**

"And on the **Benchmark** screen we compare our small language models across tasks, so the platform's model routing is grounded in measured results rather than guesswork. That's DevSLM — a local, offline, secure AI engineering platform. Thank you for your time."

---

## 3. Timing cheat-sheet

| Time | Screen | Action |
| --- | --- | --- |
| 0:00–0:15 | Unlock | PIN `12345678` → Unlock |
| 0:15–0:45 | Dashboard | Point at stats → agents → quality → system status |
| 0:45–1:35 | Code Analysis | Open `messy.py` → **Run scan** → adapters → AI review → history |
| 1:35–2:05 | Tests | Coverage → suites → **Run all** → Run gate |
| 2:05–2:45 | AI Agents | Code Review chat → Multi-Agent Workflow graph |
| 2:45–3:25 | Security | Switch repo → **Scan Repository** → findings → safeguards → threats → audit |
| 3:25–3:50 | DevOps | Switch repo → pipeline stepper → failed step live log → environments |
| 3:50–4:00 | Benchmark | Routing + Performance → closing line |

If you're running long, trim the **Benchmark** segment first, then shorten the **Tests** and **AI Agents** narration.
