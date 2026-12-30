import { expect, test } from "@playwright/test";

/**
 * DevOps page against the real backend (no mocking) for
 * Bzreioh/devslm-deploy-demo — the repo with a real failing GitHub Actions run.
 *
 * Verifies the imp.md DevOps sections end-to-end with real data:
 *  1. CI/CD Overview — the real workflow run, branch + commit SHA, conclusion
 *  2. Pipeline Execution — the real job steps (done + failed)
 *  3. Pipeline Details — live step log streamed from GitHub
 *  4. Automated Debugging — persisted Debugging-agent diagnosis + manual trigger
 *  5. Deployment Environments — staging/canary/production with health + version
 *
 * Requires E2E_AUTH_TOKEN (a local DevSLM JWT), as in e2e/tests.spec.ts.
 */
const REPO = "Bzreioh/devslm-deploy-demo";
const RUN_ID = "52620552781";
const STEP = "deploy / Run actions/configure-pages@v5";
const TOKEN = process.env.E2E_AUTH_TOKEN ?? "";
const API = "http://localhost:8000";

test("devops page shows real pipeline, live logs, automated debugging and environments", async ({
  page,
  request,
}) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");
  // The automated-debugging assertion reads a diagnosis written by the
  // auto-debug worker; give the page room if it needs to fetch it.
  test.setTimeout(120_000);

  const headers = { Authorization: `Bearer ${TOKEN}` };
  const runs = await (
    await request.get(`${API}/api/ci/runs?repo=${REPO}`, { headers })
  ).json();
  const pipeline = await (
    await request.get(`${API}/api/ci/pipelines/${RUN_ID}?repo=${REPO}`, { headers })
  ).json();
  const debug = await (
    await request.get(`${API}/api/ci/runs/${RUN_ID}/debug?repo=${REPO}`, { headers })
  ).json();
  const envs = await (
    await request.get(`${API}/api/deploy/environments`, { headers })
  ).json();

  const run = runs.runs.find((r: { id: string }) => r.id === RUN_ID);
  expect(run, "the real failed run exists").toBeTruthy();
  expect(run.conclusion).toBe("failure");
  expect(pipeline.steps.length, "real job steps exist").toBeGreaterThan(0);
  const failed = pipeline.steps.filter((s: { state: string }) => s.state === "failed");
  expect(failed.length, "the run has real failing steps").toBeGreaterThan(0);
  expect(envs.environments.some((e: { name: string }) => e.name === "production")).toBe(true);

  await page.addInitScript((token) => {
    localStorage.setItem("devslm-token", token);
    localStorage.setItem(
      "devslm-user",
      JSON.stringify({
        id: 1,
        email: "local@devslm.local",
        name: "Local User",
        authMode: "pin",
        onboardingCompleted: true,
      }),
    );
    localStorage.setItem(
      "devslm-active-repo",
      JSON.stringify({ state: { activeRepo: "Bzreioh/devslm-deploy-demo" }, version: 0 }),
    );
  }, TOKEN);

  const pageErrors: string[] = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));

  await page.goto("/devops");

  // 1. CI/CD Overview — the real workflow run with branch + short SHA.
  await expect(page.getByRole("heading", { name: "Pipeline", level: 2 })).toBeVisible();
  await expect(page.locator("body")).toContainText(run.name, { timeout: 20000 });
  const runRow = page.locator("tr", { hasText: run.name }).first();
  await expect(runRow).toContainText(run.branch);
  await expect(runRow).toContainText(run.sha);
  await expect(runRow).toContainText("failure");

  // 2. Pipeline Execution — the real failing step renders as a step button.
  const failedStep = page.getByRole("button", { name: STEP });
  await expect(failedStep).toBeVisible({ timeout: 20000 });

  // 3. Pipeline Details — selecting the failed step streams the real GitHub job
  //    log, which contains the actual Pages failure.
  await failedStep.click();
  const output = page.locator("pre").first();
  await expect(output).toContainText("Get Pages site failed", { timeout: 30000 });
  await expect(output).toContainText("##[error]");

  // 5. Deployment Environments — real environments with health + deployed version.
  await expect(page.getByRole("heading", { name: "Environments", level: 2 })).toBeVisible();
  const envCard = page.locator("section", { has: page.getByRole("heading", { name: "Environments", level: 2 }) });
  await expect(envCard).toContainText("production");
  await expect(envCard).toContainText("staging");

  // 4. Automated Debugging — the Debugging Agent diagnosed the failure and the
  //    diagnosis is persisted + rendered (prose + proposed fix).
  await expect(page.getByRole("heading", { name: "Automated debugging", level: 2 })).toBeVisible();
  const debugCard = page.locator("section", {
    has: page.getByRole("heading", { name: "Automated debugging", level: 2 }),
  });
  const diagnoseBtn = debugCard.getByRole("button", { name: "Diagnose failure" });
  await expect(diagnoseBtn).toBeEnabled();
  await expect(debugCard.getByRole("button", { name: "Re-run pipeline" })).toBeVisible();

  if (debug.diagnosis) {
    // A saved diagnosis is shown without re-running inference.
    await expect(debugCard).toContainText(debug.diagnosis.split("\n")[0].slice(0, 40), {
      timeout: 20000,
    });
  }

  // Manual trigger: the button starts a real Debugging-agent stream, and Stop
  // cancels it (verifying the interactive path without a 10-minute wait).
  await diagnoseBtn.click();
  await expect(debugCard.getByRole("button", { name: "Stop" })).toBeVisible({ timeout: 20000 });
  await debugCard.getByRole("button", { name: "Stop" }).click();
  await expect(diagnoseBtn).toBeVisible({ timeout: 20000 });

  expect(pageErrors).toEqual([]);
});
