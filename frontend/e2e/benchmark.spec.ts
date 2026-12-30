import { expect, test } from "@playwright/test";

/**
 * Benchmark page against the real backend (no mocking) — the SLM
 * software-engineering assistant research result (offline study served from
 * backend/benchmark_summary.json).
 *
 * Verifies the sections the page renders:
 *  1. Routing — quality-optimal benchmark routing + deployed CPU (Q4_K_M) profile
 *  2. Model benchmarking hero table — every SE task incl. code completion and
 *     the Phi-4-mini models
 *  3. Safety tab — static scan of saved outputs + adversarial prompt test
 *
 * Requires E2E_AUTH_TOKEN (a local DevSLM JWT), as in e2e/code-analysis.spec.ts.
 */
const TOKEN = process.env.E2E_AUTH_TOKEN ?? "";

test("benchmark page covers the SLM software-engineering research result", async ({ page }) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");
  test.setTimeout(60_000);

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
  }, TOKEN);

  const pageErrors: string[] = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));

  await page.goto("/benchmark");

  // 1. Routing — the final per-task model recommendation.
  const routing = page.locator("section", {
    has: page.getByRole("heading", { name: "Routing" }),
  });
  await expect(routing).toBeVisible({ timeout: 30000 });
  await expect(routing).toContainText("Benchmark routing (quality-optimal)");
  await expect(routing).toContainText("CPU deployment routing (Q4_K_M)");
  await expect(routing).toContainText("Phi-4-mini base");
  await expect(routing).toContainText("Qwen2.5-Coder-3B base");

  // 2. Hero table lists every SE task and includes the Phi-4-mini models.
  const hero = page.locator("section", {
    has: page.getByRole("heading", { name: "Model benchmarking" }),
  });
  await expect(hero).toContainText("Code completion");
  await expect(hero).toContainText("Bug detection");
  await expect(hero).toContainText("Phi-4-mini");

  // 3. Safety tab — static scan + adversarial prompt smoke test with real rows.
  await page.getByRole("button", { name: "Safety", exact: true }).click();
  const safety = page.locator("section", {
    has: page.getByRole("heading", { name: "Safety evaluation" }),
  });
  await expect(safety).toContainText("Static scan of saved benchmark outputs");
  await expect(safety).toContainText("Adversarial prompt smoke test");
  await expect(safety).toContainText("slm-qwen3-base:q4_k_m");

  expect(pageErrors).toEqual([]);
});
