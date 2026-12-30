import { expect, test } from "@playwright/test";

/**
 * AI Agents page history against the real backend: a completed chat in the
 * `code-review:Bzreioh/devslm-tests-demo` thread must be seeded into the UI
 * on open (not "No messages yet"), a follow-up sent through the UI must
 * stream a reply, and after a full reload BOTH exchanges must still be
 * there — history is persisted server-side per agent+repo thread.
 *
 * Requires E2E_AUTH_TOKEN, as in e2e/tests.spec.ts. The seeded exchange is
 * created out-of-band (POST /api/agents/code-review/chat) before this runs;
 * this spec reads it back via GET .../history and asserts the UI renders it.
 */
const REPO = "Bzreioh/devslm-tests-demo";
const THREAD = `code-review:${REPO}`;
const TOKEN = process.env.E2E_AUTH_TOKEN ?? "";

test.setTimeout(600_000);

test("agents page seeds persisted history, sends follow-up, and keeps both after reload", async ({
  page,
  request,
}) => {
  test.skip(!TOKEN, "E2E_AUTH_TOKEN not set");

  const headers = { Authorization: `Bearer ${TOKEN}` };
  const hist = await (
    await request.get(
      `http://localhost:8000/api/agents/code-review/history?threadId=${encodeURIComponent(THREAD)}`,
      { headers },
    )
  ).json();
  expect(hist.messages.length).toBeGreaterThanOrEqual(2);
  const firstUser = hist.messages.find((m: { role: string }) => m.role === "user").content as string;
  const firstAssistant = hist.messages.find((m: { role: string }) => m.role === "assistant").content as string;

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

  await page.goto("/agents");
  // Seeded from persisted history — the empty state must NOT appear.
  await expect(page.locator("body")).toContainText(firstUser, { timeout: 20000 });
  await expect(page.locator("body")).toContainText(firstAssistant.slice(0, 60), { timeout: 20000 });
  await expect(page.getByText("No messages yet")).toHaveCount(0);
  expect(pageErrors).toEqual([]);

  await page.screenshot({ path: "/tmp/opencode/agents-history.png", fullPage: true });

  // Follow-up through the real UI: one streamed run, reply lands in-thread.
  const followUp = "And what does parse_languages return for an empty string? Answer in one sentence.";
  await page.getByPlaceholder(/Message the agent/).fill(followUp);
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByRole("button", { name: "Stop", exact: true })).toBeVisible({ timeout: 20000 });
  // Stream finished when Stop disappears and Send returns.
  await expect(page.getByRole("button", { name: "Send", exact: true })).toBeVisible({ timeout: 420_000 });
  await expect(page.locator("body")).toContainText("en");
  expect(pageErrors).toEqual([]);

  // Reload: both exchanges must be re-seeded from server-side history.
  await page.reload();
  await expect(page.locator("body")).toContainText(firstUser, { timeout: 20000 });
  await expect(page.locator("body")).toContainText(followUp, { timeout: 20000 });
  await expect(page.locator("body")).toContainText(firstAssistant.slice(0, 60));
  await expect(page.getByText("No messages yet")).toHaveCount(0);
  expect(pageErrors).toEqual([]);

  const after = await (
    await request.get(
      `http://localhost:8000/api/agents/code-review/history?threadId=${encodeURIComponent(THREAD)}`,
      { headers },
    )
  ).json();
  expect(after.messages.length).toBeGreaterThanOrEqual(hist.messages.length + 2);
});
