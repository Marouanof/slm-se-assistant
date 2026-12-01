import { test } from "@playwright/test";

const SHOTS: Array<[string, string]> = [
  ["/dashboard", "dashboard"],
  ["/code", "code-analysis"],
  ["/agents", "agents"],
  ["/tests", "tests"],
  ["/models", "models"],
  ["/evaluation", "evaluation"],
  ["/devops", "devops"],
  ["/security", "security"],
];

/** Capture full-page screenshots of every screen into docs/screenshots/. */
test("capture README screenshots", async ({ page }) => {
  for (const [path, name] of SHOTS) {
    await page.goto(path);
    await page.waitForTimeout(1500); // let queries + charts settle
    await page.screenshot({ path: `../docs/screenshots/${name}.png`, fullPage: true });
  }
});
