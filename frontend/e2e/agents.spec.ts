import { expect, test } from "@playwright/test";

// AI Agents screen contract:
//  - opening the screen (or switching agents, or navigating away and back)
//    must NEVER start a chat run on its own;
//  - a run starts only when the user sends a message;
//  - Stop aborts the stream and the screen shows a stopped marker.

test.setTimeout(180_000);

function trackChatPosts(page: import("@playwright/test").Page) {
  const posts: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && /\/api\/agents\/[^/]+\/chat$/.test(r.url())) {
      posts.push(r.url());
    }
  });
  return posts;
}

test("agents do not auto-run on open or switch, and Stop works", async ({ page }) => {
  const chatPosts = trackChatPosts(page);

  await page.goto("/agents");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("AI Agents");
  await page.waitForTimeout(4000);
  expect(chatPosts).toEqual([]);
  await expect(page.getByText("No messages yet")).toBeVisible();

  // Switching agents must not start anything either.
  await page.getByRole("button", { name: "DevOps", exact: true }).click();
  await page.waitForTimeout(2000);
  expect(chatPosts).toEqual([]);
  await expect(page.getByText("No messages yet")).toBeVisible();

  // Send a message: exactly one run starts, Stop becomes available.
  await page.getByPlaceholder(/Message the agent/).fill("Say hi in one word.");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByRole("button", { name: "Stop", exact: true })).toBeVisible({
    timeout: 15000,
  });
  await expect.poll(() => chatPosts.length).toBe(1);

  // Stop: stream aborts, marker shows, Send returns, no second run fires.
  await page.getByRole("button", { name: "Stop", exact: true }).click();
  await expect(page.getByRole("button", { name: "Send", exact: true })).toBeVisible({
    timeout: 15000,
  });
  await expect(page.locator("body")).toContainText("[stopped]");
  await page.waitForTimeout(2000);
  expect(chatPosts.length).toBe(1);

  // Stop is also reported to the backend so the run is not left "running":
  // the agent status endpoint must agree the agent is idle again.
  await expect
    .poll(
      async () => {
        const res = await page.request.get("http://localhost:8000/api/agents/status");
        const statuses = (await res.json()) as Array<{ id: string; status: string }>;
        return statuses.find((s) => s.id === "devops")?.status;
      },
      { timeout: 30000 },
    )
    .toBe("idle");
});

test("navigating away and back does not restart agents", async ({ page }) => {
  const chatPosts = trackChatPosts(page);
  await page.goto("/agents");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("AI Agents");
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Dashboard");
  await page.goto("/agents");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("AI Agents");
  await page.waitForTimeout(3000);
  expect(chatPosts).toEqual([]);
});
