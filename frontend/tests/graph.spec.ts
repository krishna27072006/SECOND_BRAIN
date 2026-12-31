import { test, expect } from "@playwright/test";
import { audit } from "./audit";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";

test("Graph filters, relationship evidence, neighborhood and mobile inspection", async ({
  page,
  context,
}) => {
  test.setTimeout(110000);
  await page.setViewportSize({ width: 1500, height: 980 });
  const live = process.env.GRAPH_DEMO;
  const headers = { Origin: "http://localhost:3000" };
  const signup = await context.request.post(
    "/api/v1/auth/" + (live ? "login" : "register"),
    {
      headers,
      data: live
        ? JSON.parse(readFileSync(live, "utf8"))
        : {
            name: "Riley Chen",
            email: randomUUID() + "@example.com",
            password: randomUUID(),
          },
    },
  );
  expect(signup.ok()).toBeTruthy();
  if (!live) {
    const nodes = [
      { id: "a", name: "Screen readers", kind: "tool" },
      { id: "b", name: "Alternative text", kind: "concept" },
    ];
    const edges = [{ id: "e", source: "a", target: "b", kind: "USES" }];
    await page.route("**/api/v1/graph**", (route) => {
      const url = new URL(route.request().url());
      const data = url.pathname.endsWith("/status")
        ? {
            items: [
              {
                id: "r",
                title: "Example",
                source_type: "note",
                graph_status: "ready",
              },
            ],
            batch: 10,
            counts: { ready: 1 },
          }
        : url.pathname.match(/\/(entities|relationships)\/\w+$/)
          ? {
              id: "a",
              name: "Screen readers",
              kind: "tool",
              evidence: [
                {
                  title: "Example",
                  source_type: "note",
                  quote: "Screen readers use alternative text.",
                },
              ],
            }
          : { nodes: url.searchParams.get("q") ? [nodes[0]] : nodes, edges };
      return route.fulfill({ json: data });
    });
  }
  await page.goto("/graph");
  const canvas = page.locator(".react-flow");
  const inspector = page.getByRole("complementary", {
    name: "Graph inspector",
  });
  await expect(canvas).toBeVisible({ timeout: 30000 });
  await expect(canvas.locator(".react-flow__edge").first()).toBeVisible();
  const capture = async (name: string) => {
    if (live && process.env.GRAPH_SHOTS)
      await page.screenshot({
        path: "../docs/screenshots/graph-" + name + ".png",
        animations: "disabled",
      });
  };
  await page.mouse.move(3, 3);
  await audit(page);
  await capture("workspace");
  await canvas.locator(".react-flow__edge-text").first().click({ force: true });
  await expect(inspector.getByText("Source evidence")).toBeVisible();
  if (live) {
    await inspector.locator("article button").first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.getByRole("button", { name: "Close resource" }).click();
  }
  await page.getByLabel("Search concepts").fill("Screen readers");
  await expect(canvas.locator(".react-flow__node").first()).toBeVisible();
  await canvas
    .locator(".react-flow__node")
    .filter({ hasText: /screen readers/i })
    .first()
    .click();
  await inspector.getByRole("button", { name: "Explore neighbors" }).click();
  await expect(page.getByText(/One hop/)).toBeVisible();
  await canvas
    .locator(".react-flow__node")
    .filter({ hasText: /screen readers/i })
    .first()
    .click();
  await expect(inspector.getByText("Source evidence")).toBeVisible();
  await audit(page);
  await capture("evidence");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await audit(page);
  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await page.getByLabel("All relationships").selectOption("USES");
  await expect(canvas.locator(".react-flow__edge").first()).toBeVisible();
  await capture("mobile");
  await page.getByRole("button", { name: "Resources", exact: true }).click();
  await page
    .getByRole("button", { name: "Rebuild graph", exact: true })
    .click();
  const confirm = page.getByRole("dialog", { name: "Rebuild graph evidence?" });
  await expect(confirm).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(confirm).toBeHidden();
});

test("Graph toggle and indication follow the cited evidence", async ({
  page,
  context,
}) => {
  const res = await context.request.post("/api/v1/auth/register", {
    headers: { Origin: "http://localhost:3000" },
    data: {
      email: randomUUID() + "@example.com",
      password: randomUUID(),
      name: "Riley Chen",
    },
  });
  expect(res.ok()).toBeTruthy();
  await page.route("**/api/v1/chat", (route) => {
    const { graph, question } = route.request().postDataJSON();
    const events = [
      { type: "delta", text: "Evidence" },
      {
        type: "done",
        thread: { id: randomUUID(), title: "Test" },
        sources: [
          {
            title: "Reference",
            source_type: "note",
            quote: "Evidence",
            document_id: randomUUID(),
            chunk_id: randomUUID(),
            graph_added: graph && question !== "Baseline only",
          },
        ],
        suggestions: [],
      },
    ];
    return route.fulfill({
      contentType: "text/event-stream",
      body: events.map((e) => "data: " + JSON.stringify(e) + "\n\n").join(""),
    });
  });
  await page.goto("/chat");
  const toggle = page.getByRole("button", { name: "Graph-enhanced retrieval" });
  await expect(toggle).toBeEnabled();
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  const box = page.getByLabel("Message", { exact: true });
  await box.fill("Explain");
  await box.press("Enter");
  const indicator = page.getByText("Knowledge graph enhanced", { exact: true });
  await expect(indicator).toHaveCount(1);
  await box.fill("Baseline only");
  await box.press("Enter");
  await expect(page.locator(".answer")).toHaveCount(2);
  await expect(indicator).toHaveCount(1);
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  await box.fill("Explain again");
  await box.press("Enter");
  await expect(page.locator(".answer")).toHaveCount(3);
  await expect(indicator).toHaveCount(1);
});
