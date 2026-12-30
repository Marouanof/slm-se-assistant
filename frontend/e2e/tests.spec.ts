import { expect, test } from "@playwright/test";

/**
 * Tests page end-to-end against the real backend/sandbox (no mocking):
 * a generated + run suite for Bzreioh/devslm-tests-demo must render its
 * persisted results (coverage, assertions, runtime, pass/fail) on load AND
 * after a full page reload — regression guard for the KPIs resetting to
 * placeholders because GET /api/tests dropped the stored last result.
 *
 * Requires E2E_AUTH_TOKEN (a local DevSLM JWT) in the environment:
 *   TOKEN=$(docker exec devslm-backend-1 python -c '...mint...')
 *   E2E_AUTH_TOKEN=$TOKEN npx playwright test e2e/tests.spec.ts
 */
const REPO = "Bzreioh/devslm-tests-demo";
const FILE = "transcript_tools.py";
const TOKEN = process.env.E2E_AUTH_TOKEN ?? "";

test("tests page shows persisted run statistics after load and reload", async ({ page, request }) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");

  const api = await request.get(
    `http://localhost:8000/api/tests?repo=${encodeURIComponent(REPO)}&path=${encodeURIComponent(FILE)}&type=unit`,
    { headers: { Authorization: `Bearer ${TOKEN}` } },
  );
  expect(api.ok()).toBeTruthy();
  const body = await api.json();
  expect(body.tests.length).toBeGreaterThan(0);
  expect(body.lastResult).not.toBeNull();
  const last = body.lastResult as { passed: number; assertions: number; runtimeMs: number; coverage: number | null };

  await page.addInitScript((token) => {
    localStorage.setItem("devslm-token", token);
    localStorage.setItem(
      "devslm-user",
      JSON.stringify({ id: 1, email: "admin@devslm.local", name: "Administrator", authMode: "pin", onboardingCompleted: true }),
    );
    localStorage.setItem(
      "devslm-active-repo",
      JSON.stringify({ state: { activeRepo: "Bzreioh/devslm-tests-demo" }, version: 0 }),
    );
  }, TOKEN);

  const pageErrors: string[] = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));

  await page.goto("/tests");
  await expect(page.getByText(body.tests[0].name).first()).toBeVisible({ timeout: 15000 });

  const assertStats = async () => {
    // Passed/failed strip from the persisted run.
    await expect(page.locator("body")).toContainText(`${last.passed} passed`);
    // Assertions + runtime KPIs (not the "—" placeholders).
    await expect(page.locator("body")).toContainText(`${last.assertions} assertions`);
    await expect(page.locator("body")).toContainText(`${last.runtimeMs} ms`);
    if (last.coverage != null) {
      await expect(page.locator("body")).toContainText(`${Math.round(last.coverage * 100)}%`);
    }
    expect(pageErrors).toEqual([]);
  };

  await assertStats();
  await page.screenshot({ path: "/tmp/opencode/tests-page.png", fullPage: true });

  // The regression: a reload used to wipe assertions/runtime back to "—".
  await page.reload();
  await expect(page.getByText(body.tests[0].name).first()).toBeVisible({ timeout: 15000 });
  await assertStats();
});
