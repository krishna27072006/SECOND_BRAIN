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
