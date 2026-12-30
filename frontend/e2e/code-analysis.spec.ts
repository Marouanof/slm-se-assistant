import { expect, test } from "@playwright/test";

/**
 * Code Analysis page against the real backend (no mocking) for
 * Bzreioh/devslm-analysis-demo / messy.py.
 *
 * Verifies the imp.md required sections end-to-end with real data:
 *  1. Repository Explorer — file tree, branch selector, PR selector, file content
 *  2. Static Analysis — the six real adapters (ruff/semgrep/python-static/
 *     secret-pattern/sonarqube/supply-chain) after a live "Run scan"
 *  3. AI Code Review — persisted findings with severity, category, path:line
 *     and the (previously hidden) suggested fix
 *  5. Review History — repository, target, model, findings, severity, tokens,
 *     duration
 *
 * Requires E2E_AUTH_TOKEN (a local DevSLM JWT), as in e2e/tests.spec.ts.
 */
const REPO = "Bzreioh/devslm-analysis-demo";
const FILE = "messy.py";
const TOKEN = process.env.E2E_AUTH_TOKEN ?? "";
const API = "http://localhost:8000";
const ADAPTERS = ["python-static", "ruff", "semgrep", "secret-pattern", "sonarqube", "supply-chain"];

test("code analysis page shows real explorer, static analysis, AI review and history", async ({
  page,
  request,
}) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");

  const headers = { Authorization: `Bearer ${TOKEN}` };
  const summary = await (
    await request.get(`${API}/api/quality/summary?repo=${REPO}&path=${FILE}`, { headers })
  ).json();
  const findings = await (
    await request.get(`${API}/api/findings?repo=${REPO}&path=${FILE}`, { headers })
  ).json();
  const reviews = await (
    await request.get(`${API}/api/reviews?repo=${REPO}`, { headers })
  ).json();
  expect(summary.complexity, "real complexity measured for the file").toBeGreaterThan(0);
  expect(findings.length, "persisted AI-review findings exist").toBeGreaterThan(0);
  expect(reviews.length, "persisted review runs exist").toBeGreaterThan(0);
  const run = reviews[0];
  const withPatch = findings.find((f: { suggested_patch: string }) => f.suggested_patch?.trim());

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
      JSON.stringify({ state: { activeRepo: "Bzreioh/devslm-analysis-demo" }, version: 0 }),
    );
  }, TOKEN);

  const pageErrors: string[] = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));

  await page.goto("/code");
  // 1. Repository Explorer — tree resolves to the real file.
  await expect(page.locator("body")).toContainText(FILE, { timeout: 20000 });
  // Branch selector reflects the repo's default branch; PR selector is file mode.
  await expect(page.locator('select[title^="Branch to browse"]')).toHaveValue("main");
  const prSelect = page.locator('select[title^="No open pull requests"]');
  await expect(prSelect).toBeDisabled();
  await expect(prSelect.getByRole("option", { name: /File mode/ })).toBeAttached();
  // File content is the real GitHub file (Monaco renders it).
  await expect(page.locator(".view-lines").first()).toContainText("total_with_discount", {
    timeout: 20000,
  });

  // 2. Static Analysis — live "Run scan" produces the six real adapters.
  await page.getByRole("button", { name: /Run scan/i }).click();
  // Wait for the live scan to finish and replace the hydrated counts.
  await expect(page.locator("body")).toContainText("Analyzed", { timeout: 60000 });
  for (const tool of ADAPTERS) {
    await expect(page.getByText(tool, { exact: true }).first()).toBeVisible({ timeout: 30000 });
  }
  // ruff genuinely reports the planted lint issues; opening it shows line-level detail.
  const ruffRow = page.getByText("ruff", { exact: true }).first();
  await expect(ruffRow.locator("xpath=ancestor::button")).toContainText("issues");
  await ruffRow.click();
  await expect(page.getByText(/line \d+ ·/).first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("heading", { name: "ruff issues" })).toHaveCount(0);

  // 3. AI Code Review — persisted findings with severity/category/location.
  await expect(page.locator("body")).toContainText(`${findings.length} findings`, {
    timeout: 20000,
  });
  const first = findings[0];
  await expect(page.locator("body")).toContainText(first.message.slice(0, 40));
  await expect(page.locator("body")).toContainText(`${first.path}:${first.line}`);

  // Suggested fix is now reviewable directly on the finding (file mode too).
  if (withPatch) {
    const fix = page.getByText("Suggested fix", { exact: true }).first();
    await fix.click();
    await expect(page.locator("pre", { hasText: withPatch.suggested_patch.slice(0, 24) }).first())
      .toBeVisible();
  }

  // 5. Review History — repository, model, findings, tokens, duration.
  await expect(page.getByRole("heading", { name: "Review history", level: 2 })).toBeVisible();
  await expect(page.locator("body")).toContainText(REPO);
  const row = page.locator("tr", { hasText: run.model }).first();
  await expect(row).toContainText(String(run.findings));
  await expect(row).toContainText(String(run.tokensUsed));
  if (run.durationMs) await expect(row).toContainText(`${run.durationMs} ms`);

  expect(pageErrors).toEqual([]);

  // Persisted state survives a full reload (adapters + findings hydrate).
  await page.reload();
  await expect(page.getByText("ruff", { exact: true }).first()).toBeVisible({ timeout: 20000 });
  await expect(page.locator("body")).toContainText(`${findings.length} findings`, {
    timeout: 20000,
  });
  expect(pageErrors).toEqual([]);
});

test("code completion panel returns a real SLM continuation (no mock)", async ({ page }) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");
  test.setTimeout(180_000);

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
      JSON.stringify({ state: { activeRepo: "Bzreioh/devslm-analysis-demo" }, version: 0 }),
    );
  }, TOKEN);

  const pageErrors: string[] = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));

  await page.goto("/code");

  // Code Completion lives behind its own navigation tab.
  await page.getByRole("tab", { name: "Code Completion" }).click();

  const card = page.locator("section", {
    has: page.getByRole("heading", { name: "Code Completion" }),
  });
  await card.scrollIntoViewIfNeeded();

  // Type a real, *partial* snippet (the cursor needs more code) into the prefix
  // editor — a complete file legitimately yields an empty continuation.
  const editor = card.locator(".monaco-editor").first();
  await editor.click();
  await page.keyboard.insertText("def add(a, b):\n");
  await expect(card.locator(".view-lines")).toContainText("def add(a, b):");

  const complete = card.getByRole("button", { name: /^Complete$/ });
  await expect(complete).toBeEnabled();
  await complete.click();

  // Real inference runs on the code-completion SLM (loading indicator appears).
  await expect(card.getByText(/Running real inference/i)).toBeVisible({ timeout: 15000 });
  // ...and produces a real, non-empty continuation routed to the completion model.
  const result = card.locator("pre.text-success");
  await expect(result).toBeVisible({ timeout: 150000 });
  const text = (await result.innerText()).trim();
  expect(text.length, "the model returned a real (non-empty) continuation").toBeGreaterThan(0);
  await expect(card.getByText("slm-qwen3-base:q4_k_m")).toBeVisible();
  await expect(card.getByText(/in ·/)).toBeVisible();

  expect(pageErrors).toEqual([]);
});
