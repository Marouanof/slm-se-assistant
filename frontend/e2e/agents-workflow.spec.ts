import { expect, test } from "@playwright/test";

/**
 * AI Agents page (imp.md §2 Agent Information, §4 Multi-Agent Workflow,
 * §5 Execution Results) against the real backend — no mocking.
 *
 * The workflow runs the real LangGraph graph on a real repository change set:
 * the source branch `devslm/edit/messy.py` (created by the platform's own fix
 * flow) is compared against `main` via the GitHub compare API, and the real
 * diff is passed through plan → analyze → code → test → review → deploy →
 * monitor. Requires E2E_AUTH_TOKEN (a local DevSLM JWT).
 */
const REPO = "Bzreioh/devslm-analysis-demo";
const API = "http://localhost:8000";
const TOKEN = process.env.E2E_AUTH_TOKEN ?? "";

const USER = {
  id: 1,
  email: "local@devslm.local",
  name: "Local User",
  authMode: "pin",
  onboardingCompleted: true,
};

function signIn(page: import("@playwright/test").Page) {
  return page.addInitScript(
    ({ token, user, repo }) => {
      localStorage.setItem("devslm-token", token);
      localStorage.setItem("devslm-user", JSON.stringify(user));
      localStorage.setItem(
        "devslm-active-repo",
        JSON.stringify({ state: { activeRepo: repo }, version: 0 }),
      );
    },
    { token: TOKEN, user: USER, repo: REPO },
  );
}

test("agents page surfaces real agent information and the live LangGraph workflow", async ({
  page,
  request,
}) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");
  const headers = { Authorization: `Bearer ${TOKEN}` };

  const agents = await (await request.get(`${API}/api/agents`, { headers })).json();
  const status = await (await request.get(`${API}/api/agents/status`, { headers })).json();
  const graph = await (await request.get(`${API}/api/agents/workflow/graph`, { headers })).json();
  const repos = await (await request.get(`${API}/api/repos`, { headers })).json();
  const repoId = repos.find((r: { full_name: string }) => r.full_name === REPO).id;
  const branches = await (
    await request.get(`${API}/api/repos/${repoId}/branches`, { headers })
  ).json();

  expect(agents.length, "six specialist agents are registered").toBe(6);
  const sourceBranch = branches.find((b: { name: string; default: boolean }) => !b.default);
  expect(sourceBranch, "the demo repo has a real source branch to diff").toBeTruthy();

  const pageErrors: string[] = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));
  await signIn(page);
  await page.goto("/agents");

  // §1 Six Specialized Agents — every real agent is listed.
  for (const a of agents as Array<{ name: string }>) {
    await expect(page.getByText(a.name, { exact: true }).first()).toBeVisible({ timeout: 20000 });
  }

  // §2 Agent Information — description, responsibility, model, status and the
  // latest execution, all sourced from the live registry + status endpoint.
  await expect(page.getByRole("heading", { name: "Agent information" })).toBeVisible();
  await expect(page.locator("body")).toContainText(agents[0].description.slice(0, 24));
  await expect(page.getByText("Responsibility", { exact: true })).toBeVisible();
  await expect(page.getByText("Model", { exact: true })).toBeVisible();
  await expect(page.getByText("Status", { exact: true })).toBeVisible();
  await expect(page.getByText("Latest execution", { exact: true })).toBeVisible();
  expect(status.length, "status endpoint reports every agent").toBe(6);
  // The selected agent's status label matches the backend's real value.
  const first = status.find((s: { id: string }) => s.id === agents[0].id);
  await expect(page.getByText(first.status, { exact: true }).first()).toBeVisible();

  // MCP tools come from the agent registry (not hardcoded).
  await expect(page.getByRole("heading", { name: "MCP tools" })).toBeVisible();
  for (const tool of agents[0].tools.slice(0, 3)) {
    await expect(page.getByText(tool, { exact: true }).first()).toBeVisible();
  }

  // §4 Multi-Agent Workflow — the graph rendered is the real compiled topology.
  await page.getByRole("tab", { name: "Multi-Agent Workflow" }).click();
  await expect(page.getByRole("heading", { name: "Multi-Agent Workflow" })).toBeVisible();
  for (const node of graph.nodes as string[]) {
    await expect(page.locator(`[data-node="${node}"]`)).toBeVisible();
  }
  await expect(page.locator(`[data-node="${graph.nodes[0]}"]`)).toHaveAttribute(
    "data-state",
    "pending",
  );
  await expect(page.locator("body")).toContainText(
    `${graph.fixEdge[0]} → ${graph.fixEdge[1]}`,
  );

  // Launcher is populated with the real repository / source branches.
  await expect(page.getByLabel("Workflow repository")).toHaveValue(REPO);
  await expect(
    page.getByLabel("Workflow source branch").getByRole("option", { name: sourceBranch.name }),
  ).toBeAttached();

  // §5 Recent workflow runs are the persisted trajectories (real rows).
  await expect(page.getByRole("heading", { name: "Recent workflow runs" })).toBeVisible();

  expect(pageErrors).toEqual([]);
});

test("running the workflow streams real LangGraph node transitions", async ({
  page,
  request,
}) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");
  // The CPU model generates ~5 tok/s and a node caps at 2048 tokens, so the
  // first real node takes several minutes; allow a generous budget.
  test.setTimeout(900_000);

  const headers = { Authorization: `Bearer ${TOKEN}` };
  const graph = await (await request.get(`${API}/api/agents/workflow/graph`, { headers })).json();
  const agents = await (await request.get(`${API}/api/agents`, { headers })).json();
  const entry = graph.nodes[0] as string;

  const runs: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/agents/workflow/run")) runs.push(r.url());
  });

  await signIn(page);
  await page.goto("/agents");
  await page.getByRole("tab", { name: "Multi-Agent Workflow" }).click();
  await expect(page.getByLabel("Workflow source branch")).toBeVisible({ timeout: 20000 });

  await page.getByRole("button", { name: "Run workflow" }).click();

  // Exactly one real run starts, and the UI enters the running state.
  await expect(page.getByRole("button", { name: "Stop" }).first()).toBeVisible();
  await expect(page.locator("body")).toContainText("Running LangGraph workflow");
  await expect.poll(() => runs.length).toBe(1);

  // The graph's entry node is really executing.
  await expect(page.locator(`[data-node="${entry}"]`)).toHaveAttribute("data-state", "active");

  // The first node genuinely completes: a real SSE frame flips it to `done`
  // and carries the model's actual token count + latency.
  await expect(page.locator(`[data-node="${entry}"]`)).toHaveAttribute("data-state", "done", {
    timeout: 780_000,
  });
  await expect(page.locator(`[data-node="${entry}"]`)).toContainText("tok ·");

  // The transition is recorded with the node's mapped agent's display name.
  const agentName = agents.find((a: { id: string }) => a.id === graph.agents[entry]).name;
  await expect(page.locator("ol li", { hasText: entry }).first()).toContainText(agentName);

  // Stop cleanly returns to a stable state without a second run.
  await page.getByRole("button", { name: "Stop" }).first().click();
  await expect(page.getByRole("button", { name: "Run workflow" })).toBeVisible();
  expect(runs.length).toBe(1);

  // The run is persisted as a real trajectory row the backend can list.
  await expect
    .poll(
      async () => {
        const res = await request.get(`${API}/api/ops/trajectories?limit=10`, { headers });
        const { trajectories } = (await res.json()) as {
          trajectories: Array<{ threadId: string }>;
        };
        return trajectories.some((t) => t.threadId.startsWith("workflow:"));
      },
      { timeout: 30000 },
    )
    .toBe(true);
});
