import { audit } from "./audit";
import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("Public article, publisher transcript, summaries, related resources and citations", async ({
  page,
  context,
}) => {
  test.skip(!process.env.LIVE_SOURCES, "Requires public websites and Gemini");
  test.setTimeout(220000);
  page.setDefaultTimeout(8000);
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const capture = async (name: string) => {
    if (process.env.SOURCE_SHOTS)
      await page.screenshot({
        path: "../docs/screenshots/" + name + ".png",
        animations: "disabled",
      });
  };
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Riley Chen");
  await page.getByLabel("Email address").fill(randomUUID() + "@example.com");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  await button("Create account").click();
  await page.getByRole("link", { name: "Knowledge Library" }).click();
  const site = "https://www.w3.org/WAI/fundamentals/accessibility-intro/";
  const video = "https://www.youtube.com/watch?v=20SHvU2PKsM";
  const dialog = page.getByRole("dialog");
  const row = (text: string) =>
    page.getByRole("button", { name: new RegExp(text + " .*completed", "i") });
  const link = page.getByRole("link", { name: "Add resource" });
  for (const [name, url, title] of [
    ["Website", site, "Accessibility essentials"],
    ["YouTube", video, "Accessible design in practice"],
  ]) {
    await link.click();
    await dialog.getByRole("button", { name, exact: true }).click();
    await page.getByLabel(name + " URL").fill(url);
    await page.getByLabel("Title", { exact: true }).fill(title);
    if (name === "YouTube") {
      await audit(page);
      await capture("import-video");
    }
    await button(
      name === "YouTube" ? "Import video" : "Import website",
    ).click();
    await expect(row(title)).toBeVisible({ timeout: 60000 });
  }
  await audit(page);
  await capture("sources");
  await button("Websites").click();
  await expect(row("Accessible design in practice")).toHaveCount(0);
  await button("All").click();
  await row("Accessibility essentials").click();
  await expect(dialog.getByRole("link", { name: site })).toBeVisible();
  const related = dialog.getByRole("button", {
    name: "Accessible design in practice",
  });
  await expect(related).toBeVisible();
  await capture("article-preview");
  await button("Generate summary").click();
  await expect(
    dialog.getByText("AI-generated summary").or(button("Retry summary")),
  ).toBeVisible({ timeout: 52000 });
  if (await button("Retry summary").isVisible()) {
    await expect(
      page.getByRole("alert").filter({ hasText: /timed out/i }),
    ).toBeVisible();
    await button("Retry summary").click();
  }
  await expect(dialog.getByText("AI-generated summary")).toBeVisible({
    timeout: 52000,
  });
  await expect(dialog).toContainText(/accessib/i);
  await audit(page);
  await capture("summary");
  await related.click();
  await expect(
    dialog.getByRole("link", { name: /Watch at/ }).first(),
  ).toHaveAttribute("href", /t=\d+s/);
  await audit(page);
  await capture("transcript");
  await page.setViewportSize({ width: 390, height: 844 });
  await audit(page);
  await capture("sources-mobile");
  await button("Close resource").click();
  await audit(page);
  await page.setViewportSize({ width: 1440, height: 960 });
  await row("Accessibility essentials").click();
  await expect(dialog.getByText("AI-generated summary")).toBeVisible();
  await button("Close resource").click();
  await page.getByRole("link", { name: "AI Chat" }).click();
  await button("Choose sources, All sources").click();
  for (const title of [
    "Accessibility essentials",
    "Accessible design in practice",
  ])
    await dialog.getByLabel(title).check();
  await button("Done").click();
  await page
    .getByRole("textbox", { name: "Message" })
    .fill(
      "Use both the article and the video transcript. Explain how web accessibility helps people with disabilities and give examples from each source.",
    );
  await button("Send message").click();
  await expect(button("Copy response").or(button("Retry"))).toBeVisible({
    timeout: 52000,
  });
  if (await button("Retry").isVisible()) {
    await expect(
      page.getByRole("alert").filter({ hasText: /timed out/i }),
    ).toBeVisible();
    await button("Retry").click();
  }
  await expect(button("Copy response")).toBeVisible({ timeout: 90000 });
  await page
    .getByRole("button", { name: /Accessible design in practice YouTube/ })
    .first()
    .click();
  await expect(dialog.getByRole("link", { name: /Watch at/ })).toHaveAttribute(
    "href",
    /youtube\.com\/watch\?v=20SHvU2PKsM&t=\d+s/,
  );
  await expect(dialog).toContainText("Full passage");
  await audit(page);
  await capture("video-citation");
  await button("Close").click();
  await page
    .getByRole("button", { name: /Accessibility essentials Website/ })
    .first()
    .click();
  await expect(dialog.getByRole("link")).toHaveAttribute("href", site);
  await button("Close").click();
  const docs = await (await context.request.get("/api/v1/documents")).json();
  expect(docs).toHaveLength(2);
  for (const doc of docs)
    expect(
      (
        await context.request.delete("/api/v1/documents/" + doc.id, {
          headers: { Origin: "http://localhost:3000" },
        })
      ).ok(),
    ).toBeTruthy();
});

test("Paste and upload captions on mobile, retry in place and keep timestamps", async ({
  page,
  context,
}) => {
  test.skip(!process.env.LIVE_SOURCES, "Requires public websites and Gemini");
  test.setTimeout(220000);
  page.setDefaultTimeout(8000);
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Riley Chen");
  await page.getByLabel("Email address").fill(randomUUID() + "@example.com");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  await button("Create account").click();
  await button("Open menu").click();
  await page.getByRole("link", { name: "Knowledge Library" }).click();

  const video = "https://www.youtube.com/watch?v=20SHvU2PKsM";
  const dialog = page.getByRole("dialog");
  const row = (text: string) =>
    page.getByRole("button", { name: new RegExp(text + " .*completed", "i") });
  const link = page.getByRole("link", { name: "Add resource" });

  const title = "Accessible controls";
  await link.click();
  await dialog.getByRole("button", { name: "YouTube", exact: true }).click();
  await page.getByLabel("YouTube URL").fill(video);
  await page.getByLabel("Title", { exact: true }).fill(title);
  await dialog.getByText("Add captions or transcript", { exact: true }).click();
  const paste = dialog.getByLabel("Transcript", { exact: true });
  await paste.fill("[]");
  await button("Import video").click();
  await page
    .getByRole("button", { name: /Accessible controls .*failed/i })
    .click();
  await expect(dialog.getByRole("link", { name: /Tactiq/ })).toHaveAttribute(
    "href",
    "https://tactiq.io/tools/youtube-transcript",
  );
  await expect(
    dialog.getByRole("link", { name: /Open YouTube/ }),
  ).toHaveAttribute("href", video);
  await audit(page);
  await paste.fill(
    "(0:08) Keyboard controls help people navigate.\n1:20 — Captions convey speech.",
  );
  await button("Retry").click();
  await expect(row(title)).toBeVisible({ timeout: 60000 });
  await row(title).click();
  await expect(
    dialog.getByRole("link", { name: "Watch at 1:20" }),
  ).toHaveAttribute("href", video + "&t=80s");
  await button("Close resource").click();
  const docs = async () =>
    await (await context.request.get("/api/v1/documents")).json();
  const remove = async () => {
    const items = await docs();
    expect(items).toHaveLength(1);
    expect(
      (
        await context.request.delete("/api/v1/documents/" + items[0].id, {
          headers: { Origin: "http://localhost:3000" },
        })
      ).ok(),
    ).toBeTruthy();
  };
  await remove();
  await page.reload();
  await link.click();
  await dialog.getByRole("button", { name: "YouTube", exact: true }).click();
  await page.getByLabel("YouTube URL").fill(video);
  await page.getByLabel("Title", { exact: true }).fill(title);
  await dialog.getByText("Add captions or transcript", { exact: true }).click();
  const note = "Screen readers announce accessible controls.";
  await dialog
    .getByLabel(/Caption file/)
    .setInputFiles({
      name: "controls.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(note),
    });
  await expect(paste).toHaveValue(note);
  await button("Import video").click();
  await expect(row(title)).toBeVisible({ timeout: 60000 });
  await row(title).click();
  await expect(dialog.getByText(/No timestamps/)).toBeVisible();
  await remove();
});
