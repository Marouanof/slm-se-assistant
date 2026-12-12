import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

// The spec's 5-minute demo script, executed end-to-end against the running
// stack. Bring it up first (`docker compose up`), then run `make e2e`.

async function nav(page: Page, label: string) {
  await page.getByRole("link", { name: label, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(label);
}

test("5-minute demo runs with zero failed clicks", async ({ page }) => {
  // 1 · Dashboard -> Code Analysis (2 clicks)
  await page.goto("/dashboard");
  const recent = page.locator("section", { has: page.getByRole("heading", { name: "Recent pull requests" }) });
  await recent.locator("li button").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Code Analysis");
  await page.getByRole("button", { name: "users.py", exact: true }).click();

  // 2 · Start the explicit review -> apply a fix (3 clicks)
  await page.getByRole("button", { name: "Start AI Review" }).click();
  const findingApply = page.getByRole("button", { name: "Apply", exact: true }).first();
  await expect(findingApply).toBeVisible({ timeout: 20_000 });
  await findingApply.click();
  await page.getByRole("button", { name: "Apply patch" }).click();
  await expect(page.getByText(/Fix applied to branch/)).toBeVisible();

  // 3 · Chat with an agent -> apply the suggestion (2 clicks)
  await nav(page, "AI Agents");
  await page.waitForTimeout(1500); // let the greeting stream settle
  await page.getByPlaceholder(/Message the agent/).fill("/review src/api/users.py");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  const chatApply = page.getByRole("button", { name: "Apply", exact: true }).last();
  await expect(chatApply).toBeVisible({ timeout: 25_000 });
  await chatApply.click();
  await expect(page.getByText(/Fix applied to branch/)).toBeVisible();

  // 4 · Tests -> commit the generated suite
  await nav(page, "Tests");
  await page.getByRole("button", { name: "COMMIT TESTS" }).click();
  await expect(page.getByText(/Tests committed to/)).toBeVisible();

  // 5 · Models -> fine-tuning tab -> stream a training loss curve
  await nav(page, "Models");
  await page.getByRole("button", { name: "Fine-tuning" }).click();
  await page.locator("li", { hasText: "training" }).first().getByRole("button").first().click();
  await expect(page.getByRole("heading", { name: "Loss curve" })).toBeVisible();

  // 6 · Evaluation -> export the Markdown report
  await nav(page, "Evaluation");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "EXPORT REPORT" }).click();
  expect((await download).suggestedFilename()).toBe("devslm-evaluation-report.md");

  // 7 · DevOps -> promote production (creates a pending approval)
  await nav(page, "DevOps");
  await page.getByRole("button", { name: "Promote", exact: true }).click();
  await expect(page.getByText(/Promotion pending approval #/)).toBeVisible();

  // 8 · Security -> approve the pending promotion
  await nav(page, "Security");
  const approve = page.getByRole("button", { name: "APPROVE" }).first();
  await expect(approve).toBeVisible({ timeout: 20_000 });
  await approve.click();
  await expect(page.getByText(/approved/)).toBeVisible();
});
