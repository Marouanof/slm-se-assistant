import { expect, test } from "@playwright/test";

/**
 * Code Analysis page against the real backend for Bzreioh/devslm-tests-demo:
 * after a real scan + AI review have been persisted server-side, opening the
 * page must show the quality tiles, the static-analysis adapters, the AI
 * findings and the review-history row — also after a full reload. Regression
 * guard for the adapters/findings existing only in the session that ran them.
 *
 * Requires E2E_AUTH_TOKEN (a local DevSLM JWT) in the environment, as in
 * e2e/tests.spec.ts.
 */
const REPO = "Bzreioh/devslm-tests-demo";
const FILE = "transcript_tools.py";
const TOKEN = process.env.E2E_AUTH_TOKEN ?? "";

test("code analysis page shows persisted scan, findings and history after load and reload", async ({
  page,
  request,
}) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");

  const headers = { Authorization: `Bearer ${TOKEN}` };
  const summary = await (
    await request.get(`http://localhost:8000/api/quality/summary?repo=${REPO}&path=${FILE}`, { headers })
  ).json();
  const findings = await (
    await request.get(`http://localhost:8000/api/findings?repo=${REPO}&path=${FILE}`, { headers })
  ).json();
  const scans = await (
    await request.get(`http://localhost:8000/api/quality/scans?repo=${REPO}&kind=quality`, { headers })
  ).json();
  const reviews = await (
    await request.get(`http://localhost:8000/api/reviews?repo=${REPO}`, { headers })
  ).json();
  expect(findings.length).toBeGreaterThan(0);
  expect(scans.length).toBeGreaterThan(0);
  expect(reviews.length).toBeGreaterThan(0);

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

  await page.goto("/code");
  // File tree + editor resolve, quality tiles come from the persisted summary.
  await expect(page.locator("body")).toContainText("transcript_tools.py", { timeout: 20000 });
  await expect(page.getByText("Coverage", { exact: true }).first()).toBeVisible();
  await expect(page.locator("body")).toContainText(`${Math.round(summary.coverage * 100)}%`);
  await expect(page.locator("body")).toContainText(String(summary.complexity));

  await page.goto("/code"); // ensure the analysis cards have mounted
  // Static analysis adapters hydrate from the last persisted scan.
  await expect(page.getByText("python-static").first()).toBeVisible({ timeout: 20000 });
  await expect(page.getByText("ruff").first()).toBeVisible();
  // AI review findings hydrate from persisted Finding rows.
  await expect(page.locator("body")).toContainText(`${findings.length} findings`, { timeout: 20000 });
  await expect(page.locator("body")).toContainText(findings[0].message.slice(0, 60));
  // Review history lists the persisted run(s).
  await expect(page.locator("body")).toContainText("Review history");
  expect(pageErrors).toEqual([]);

  await page.screenshot({ path: "/tmp/opencode/code-analysis.png", fullPage: true });

  await page.reload();
  await expect(page.getByText("python-static").first()).toBeVisible({ timeout: 20000 });
  await expect(page.locator("body")).toContainText(`${findings.length} findings`, { timeout: 20000 });
  expect(pageErrors).toEqual([]);
});
