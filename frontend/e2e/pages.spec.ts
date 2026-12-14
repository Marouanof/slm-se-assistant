import { expect, test } from "@playwright/test";

// Frontend smoke test: every screen loads against the real backend with no
// page errors. Run with the stack up (`docker compose up -d && make e2e`).

const PAGES: Array<[string, string]> = [
  ["/dashboard", "Dashboard"],
  ["/code", "Code Analysis"],
  ["/agents", "AI Agents"],
  ["/tests", "Tests"],
  ["/models", "Models"],
  ["/evaluation", "Evaluation"],
  ["/devops", "DevOps"],
  ["/security", "Security"],
];

for (const [path, heading] of PAGES) {
  test(`page ${path} loads`, async ({ page }) => {
    const pageErrors: string[] = [];
    page.on("pageerror", (e) => pageErrors.push(e.message));
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading, {
      timeout: 15000,
    });
    await page.waitForTimeout(2500);
    expect(pageErrors).toEqual([]);
  });
}

test("evaluation page shows the offline benchmark study", async ({ page }) => {
  await page.goto("/evaluation");
  await expect(page.getByText("Offline benchmark")).toBeVisible({ timeout: 15000 });
  const body = page.locator("body");
  await expect(body).toContainText("Phi-4-mini-instruct");
  await expect(body).toContainText("Qwen2.5-Coder-3B-Instruct");
  await expect(body).toContainText("Qwen2.5-Coder-1.5B SFT-v3");
  await expect(body).toContainText("pass@1");
  await expect(body).toContainText("670");
});

test("root redirects to dashboard", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/dashboard$/);
});
