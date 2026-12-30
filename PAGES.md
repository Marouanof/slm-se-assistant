# DevSLM Pages

- **Page name:** Onboarding (`/onboarding`) — four-step first-launch setup wizard (Welcome, Local Security, GitHub, Ready) shown before the app shell is accessible.
  - **Purpose:** Create the local password/PIN and confirm it, save the one-time recovery key, optionally connect a GitHub token or skip, then complete setup and enter the Dashboard; already-configured users can instead keep their credential or change it.

- **Page name:** Unlock (`/unlock`) — authentication screen for returning users with an already-configured local credential.
  - **Purpose:** Unlock DevSLM with the configured PIN/password, reset a forgotten credential with the recovery key, or perform the destructive `RESET` local reset that erases the local secret, recovery key, and saved GitHub token and restarts onboarding.

- **Page name:** Dashboard (`/dashboard`, also `/`) — read-mostly overview hub of platform activity and system status.
  - **Purpose:** View counts of code reviews, generated tests, detected issues, and repositories; check agent running/idle status, active repository, backend/model/GitHub status; connect GitHub or import repositories when prompted; and browse/filter recent activity across agents, testing, analysis, security, and DevOps.

- **Page name:** Code Analysis (`/code`) — repository browser and code-review workspace for the active repository.
  - **Purpose:** Browse files by branch or open a pull request's diff, run static-analysis scans and streamed AI reviews, apply a finding as a PR review comment, edit files in write mode and save them to a `devslm/edit/<file>` branch, and view persisted review history.

- **Page name:** AI Agents (`/agents`) — chat interface for selecting an AI agent and conversing with it in a repository-grounded thread.
  - **Purpose:** Select an agent (code-review, test-gen, debug, docs, refactor, devops), view its MCP tools and repository context, send streaming chat messages (with `/review`, `/fix`, `/test` prefixes), stop a running reply, copy agent messages, and clear the thread history with New.

- **Page name:** Tests (`/tests`) — AI test generation and execution workspace for a selected Python file in the active repository.
  - **Purpose:** Choose a Python file and test type (unit, integration, api, regression), generate or regenerate tests, run the suite with live output, view coverage and results, and commit the generated tests to a `devslm/tests/<path>` branch.

- **Page name:** Benchmark (`/benchmark`) — read-only presentation of a packaged, offline model-benchmark study and the live inference-runtime profile.
  - **Purpose:** Compare models across software-engineering tasks and inspect Performance, Efficiency, Optimisations, and Quality tabs, the prompt registry, and runtime settings (model, quantization, context, threads, RAM guard); no benchmark run can be started from this page.

- **Page name:** DevOps (`/devops`) — monitoring view for the active repository's GitHub Actions pipelines, environments, and deployments.
  - **Purpose:** Inspect recent workflow runs and per-step streamed logs, view environment health/version/URL, request production promotion or rollback (which stays pending until approved on Security), toggle auto-triggering the debugging agent on failure, and review deployment history.

- **Page name:** Security (`/security`) — security operations page covering scanning, safeguards, threats, approvals, and audit activity for the active repository.
  - **Purpose:** Run a repository security scan and view findings by severity/file/line, toggle runtime safeguards, filter and inspect the live threat stream, approve or reject pending human-approval requests, and view the audit log.

- **Page name:** Settings (`/settings`) — configuration page with Local Security and GitHub cards.
  - **Purpose:** View/change the local credential, regenerate the recovery key, lock DevSLM or restart the setup wizard, and connect/sync/disconnect a GitHub token (with token source, masked token, scopes, and webhook-secret status).
