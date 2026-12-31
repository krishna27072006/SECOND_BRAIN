import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { audit } from "./audit";
async function login(page: Page) {
  const result = await page.request.post("/api/v1/auth/register", {
    headers: { Origin: "http://localhost:3000" },
    data: {
      name: "Demo Reader",
      email: randomUUID() + "@example.com",
      password: randomUUID(),
    },
  });
  expect(result.ok()).toBeTruthy();
}
test("Memory review, editing and retrieval control", async ({ page }) => {
  test.setTimeout(90000);
  await login(page);
  await page.goto("/memory");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const draft = page.getByRole("textbox", { name: "Memory", exact: true });
  await expect(page.getByText("No memories yet")).toBeVisible();
  await button("New memory").click();
  await draft.fill("I prefer diagrams");
  await page.route("**/memories/suggest", (r) =>
    r.fulfill({
      json: { content: "I prefer diagrams", category: "Preference" },
    }),
  );
  await button("Suggest from draft").click();
  await button("Reject").click();
  await expect(page.getByText("No memories yet")).toBeVisible();
  await button("New memory").click();
  await draft.fill("I prefer diagrams");
  await button("Suggest from draft").click();
  await button("Approve memory").click();
  await expect(
    page.getByText("I prefer diagrams", { exact: true }),
  ).toBeVisible({ timeout: 35000 });
  await audit(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await button("Edit memory").click();
  await draft.fill("I prefer short diagrams");
  await button("Save memory").click();
  await expect(
    page.getByText("I prefer short diagrams", { exact: true }),
  ).toBeVisible();
  const toggle = page.getByRole("switch");
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  await audit(page);
  await button("Delete memory").click();
  await button("Delete").click();
  await expect(page.getByText("No memories yet")).toBeVisible();
});

test("Insights history, contextual differences and citation previews", async ({
  page,
}) => {
  await login(page);
  const docs = ["Atlas field notes", "Atlas handbook"].map((title, i) => ({
    id: String(i),
    title,
    status: "completed",
    source_type: "note",
  }));
  const claims = docs.map((doc, i) => {
    const text = "The beacon interval is " + (i ? 60 : 42) + " seconds.";
    return {
      text,
      source: {
        title: doc.title,
        document_id: doc.id,
        chunk_id: doc.id,
        quote: text,
        source_type: "note",
      },
    };
  });
  const result = {
    id: "one",
    created_at: new Date().toISOString(),
    document_ids: ["0", "1"],
    findings: [
      {
        kind: "Theme",
        text: "Both discuss beacon timing.",
        sources: claims.map((c) => c.source),
      },
    ],
    conflicts: [
      {
        classification: "Direct contradiction",
        claims,
        context: "Same device and conditions",
        explanation: "The intervals disagree.",
      },
    ],
  };
  await page.route("**/api/v1/documents", (r) => r.fulfill({ json: docs }));
  await page.route("**/api/v1/insights", (r) =>
    r.fulfill({ json: r.request().method() === "GET" ? [] : result }),
  );
  await page.route("**/api/v1/sources/*", (r) =>
    r.fulfill({ json: { content: claims[0].text } }),
  );
  await page.goto("/insights");
  for (const d of docs)
    await page.getByRole("button", { name: d.title, exact: true }).click();
  await page.getByRole("button", { name: "Generate insights" }).click();
  await expect(page.getByText("Direct contradiction")).toBeVisible();
  await audit(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await audit(page);
  await page.getByRole("article").last().getByRole("button").first().click();
  await expect(page.getByRole("dialog")).toContainText("Full passage");
  await audit(page);
  await page.keyboard.press("Escape");
  await page
    .getByRole("button", { name: /Atlas field notes · Atlas handbook/ })
    .click();
  await expect(page.getByText(/Saved report ·/)).toBeVisible();
});
