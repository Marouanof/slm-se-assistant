import { expect, test } from "@playwright/test";

/**
 * Dashboard end-to-end against the real backend (no mocking):
 * unlocks the app through the real /unlock UI with the local PIN, then verifies
 * the six statistics tiles, the six specialized agents with their
 * Idle/Running/Completed/Failed state, the Quality Overview (coverage,
 * vulnerabilities, complexity, maintainability), the Recent Activity feed and
 * the System Status rows — all sourced from real persisted data via
 * GET /api/metrics/dashboard.
 *
 * Requires E2E_PIN (the local DevSLM PIN) in the environment.
 */
const PIN = process.env.E2E_PIN ?? "";
const REPO = "Bzreioh/devslm-analysis-demo";

const AGENT_NAMES = [
  "Code Review",
  "Test Generation",
  "Debugging",
  "Documentation",
  "Refactor",
  "DevOps",
];

function fmt(n: number): string {
  return new Intl.NumberFormat("en-US").format(n);
}

async function unlock(page: import("@playwright/test").Page) {
  await page.goto("/unlock");
  await page.locator("#unlock-secret").fill(PIN);
  await page.getByRole("button", { name: "Unlock" }).click();
  await expect(page).toHaveURL(/\/dashboard$/, { timeout: 20000 });
}

test("dashboard shows real statistics, agents, quality, activity and system status", async ({
  page,
  request,
}) => {
  test.skip(!PIN, "E2E_PIN not set");

  // Real login through the UI; a token is produced by the backend /unlock call.
  await unlock(page);

  const token = await page.evaluate(() => localStorage.getItem("devslm-token"));
  expect(token, "local session token persisted after UI unlock").toBeTruthy();

  const headers = { Authorization: `Bearer ${token}` };
  const dashboard = await (
    await request.get("http://localhost:8000/api/metrics/dashboard?limit=25", { headers })
  ).json();
  const { stats, quality, recentActivity } = dashboard as {
    stats: Record<string, number>;
    quality: {
      coverage: number | null;
      coverageMeasured: boolean;
      vulnerabilities: number;
      issues: number;
      complexity: number | null;
      complexityMeasured: boolean;
      maintainability: string;
    };
    recentActivity: Array<{ title: string; target: string }>;
  };

  // Keep the active repo deterministic for the System Status row.
  await page.evaluate(
    (repo) =>
      localStorage.setItem(
        "devslm-active-repo",
        JSON.stringify({ state: { activeRepo: repo }, version: 0 }),
      ),
    REPO,
  );

  const pageErrors: string[] = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));

  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Dashboard", {
    timeout: 20000,
  });

  // 1. Statistics — one compact strip of real aggregated metrics.
  const statsSection = page.locator('section[aria-label="Statistics"]');
  const metrics = statsSection.locator("[data-stat]");
  await expect(metrics).toHaveCount(6);
  const tile = (label: string) => metrics.filter({ hasText: label });

  await expect(tile("Connected repositories")).toContainText(fmt(stats.repositories));
  await expect(tile("Code reviews")).toContainText(fmt(stats.codeReviews));
  await expect(tile("Tests generated")).toContainText(fmt(stats.testsGenerated));
  await expect(tile("Issues detected")).toContainText(fmt(stats.issuesDetected));
  await expect(tile("Successful test runs")).toContainText(fmt(stats.successfulTestRuns));
  await expect(tile("Avg inference latency")).toContainText(fmt(stats.avgLatencyMs));

  // 2. Agents — six specialized agents + real four-state status.
  const agentsCard = page
    .locator("section")
    .filter({ has: page.getByRole("heading", { name: "Agents", level: 2 }) });
  await expect(agentsCard.getByRole("button")).toHaveCount(6);
  for (const name of AGENT_NAMES) {
    await expect(agentsCard.getByText(name, { exact: true })).toBeVisible();
  }
  await expect(agentsCard.getByText(/^(idle|running|completed|failed)$/).first()).toBeVisible();

  // 4. Quality Overview — real persisted measurements.
  const qualityCard = page
    .locator("section")
    .filter({ has: page.getByRole("heading", { name: "Quality Overview", level: 2 }) });
  await expect(qualityCard.getByText("Code coverage", { exact: true })).toBeVisible();
  await expect(qualityCard.getByText("Vulnerabilities", { exact: true })).toBeVisible();
  await expect(qualityCard.getByText("Code complexity", { exact: true })).toBeVisible();
  await expect(qualityCard.getByText("Maintainability", { exact: true })).toBeVisible();

  if (quality.coverageMeasured) {
    await expect(
      qualityCard.getByText(`${Math.round((quality.coverage ?? 0) * 100)}%`, { exact: true }),
    ).toBeVisible();
  }
  await expect(qualityCard.getByText(fmt(quality.vulnerabilities), { exact: true })).toBeVisible();
  if (quality.complexityMeasured) {
    await expect(
      qualityCard.getByText((quality.complexity ?? 0).toFixed(1), { exact: true }),
    ).toBeVisible();
  }
  await expect(qualityCard.getByText(quality.maintainability, { exact: true })).toBeVisible();

  // 5. System Status — backend, model runtime, GitHub, active repository.
  const systemCard = page
    .locator("section")
    .filter({ has: page.getByRole("heading", { name: "System Status", level: 2 }) });
  await expect(systemCard.getByText("Backend", { exact: true })).toBeVisible();
  await expect(systemCard.getByText("Model runtime", { exact: true })).toBeVisible();
  await expect(systemCard.getByText("GitHub", { exact: true })).toBeVisible();
  await expect(systemCard.getByText("Active repository", { exact: true })).toBeVisible();
  await expect(systemCard.getByText("API responding", { exact: true })).toBeVisible();

  // 3. Recent Activity — real chronological feed + filter interaction.
  const activityCard = page
    .locator("section")
    .filter({ has: page.getByRole("heading", { name: "Recent Activity", level: 2 }) });
  expect(recentActivity.length).toBeGreaterThan(0);
  await expect(
    activityCard.getByText(recentActivity[0].title, { exact: false }).first(),
  ).toBeVisible();
  await activityCard.getByRole("button", { name: "Security" }).click();
  await expect(activityCard.getByRole("button", { name: "Security" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await activityCard.getByRole("button", { name: "All" }).click();

  expect(pageErrors).toEqual([]);

  // Success state is stable across a full reload.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Dashboard", {
    timeout: 20000,
  });
  await expect(
    page.locator('section[aria-label="Statistics"]').locator("[data-stat]"),
  ).toHaveCount(6);
  await expect(qualityCard.getByText(quality.maintainability, { exact: true })).toBeVisible();
  expect(pageErrors).toEqual([]);
});
