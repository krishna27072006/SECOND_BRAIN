import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("library note and PDF lifecycle", async ({ page, context }) => {
  test.setTimeout(120000);
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const row = (title: string) =>
    page.getByRole("button", { name: new RegExp(title) });
  const completed = async (title: string) =>
    expect(row(title)).toContainText("completed", { timeout: 45000 });
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Library Reader");
  await page.getByLabel("Email address").fill(randomUUID() + "@example.com");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  await button("Create account").click();
  await page.getByRole("link", { name: "Knowledge Library" }).click();
  await button("New note").click();
  await page.getByLabel("Title", { exact: true }).fill("Field journal");
  await page.getByLabel("Note text").fill("Samples collected near the coast.");
  await page.getByLabel("Tags", { exact: true }).fill("geology, ocean");
  await button("Save note").click();
  await completed("Field journal");
  await row("Field journal").click();
  await button("Edit").click();
  await page.getByLabel("Note text").fill("A revised field observation.");
  await button("Save changes").click();
  await completed("Field journal");
  await page.getByRole("link", { name: "Add resource" }).click();
  const sample = await context.newPage();
  await sample.setContent("<p>Coastal geology and erosion</p>");
  const buffer = await sample.pdf();
  await sample.close();
  await page
    .getByLabel("PDF file")
    .setInputFiles({
      name: "Coastal paper.pdf",
      mimeType: "application/pdf",
      buffer,
    });
  await button("Upload PDF").click();
  await completed("Coastal paper");
  await button("Notes").click();
  await expect(row("Coastal paper")).toHaveCount(0);
  await button("All").click();
  await page.getByLabel("Search library").fill("ocean");
  await expect(row("Field journal")).toBeVisible();
  await expect(row("Coastal paper")).toHaveCount(0);
  await page.getByLabel("Search library").clear();
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [name, text] of [
    ["Coastal paper", "Coastal geology and erosion"],
    ["Field journal", "A revised field observation."],
  ]) {
    await row(name).click();
    await expect(page.getByRole("dialog")).toContainText(text);
    await button("Delete").click();
    await button("Confirm delete").click();
    await expect(row(name)).toHaveCount(0);
  }
  await expect(page.getByText("Start your library")).toBeVisible();
});
