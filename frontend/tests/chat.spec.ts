import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("Chat with indexed note and paginated PDF, preview, persist and delete", async ({
  page,
  context,
}) => {
  test.setTimeout(150000);
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const capture = async (name: string) => {
    if (process.env.CHAT_SHOTS)
      await page.screenshot({
        path: "../docs/screenshots/" + name + ".png",
        animations: "disabled",
      });
  };
  const audit = async () => {
    await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
    const findings = await page.evaluate(async () => {
      const engine = (
        window as typeof window & { axe: typeof import("axe-core") }
      ).axe;
      return (
        await engine.run({
          runOnly: {
            type: "tag",
            values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
          },
        })
      ).violations.map((v) => [
        v.id,
        v.nodes.map((n) => n.target),
        v.nodes[0].failureSummary,
      ]);
    });
    expect.soft(findings).toEqual([]);
    expect
      .soft(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      )
      .toBeTruthy();
  };
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Riley Chen");
  await page.getByLabel("Email address").fill(randomUUID() + "@example.com");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  await button("Create account").click();
  await page.getByRole("link", { name: "Knowledge Library" }).click();
  await button("New note").click();
  await page.getByLabel("Title", { exact: true }).fill("Harbor team notes");
  await page
    .getByLabel("Note text")
    .fill(
      "Maya Soto coordinates Project Harbor. The field team includes six volunteers. A review meeting is scheduled for June.",
    );
  await button("Save note").click();
  const indexed = async (title: string) =>
    expect(page.getByRole("button", { name: new RegExp(title) })).toContainText(
      "completed",
      { timeout: 45000 },
    );
  await indexed("Harbor team notes");
  await page.getByRole("link", { name: "Add resource" }).click();
  const sample = await context.newPage();
  await sample.setContent(
    "<p style='break-after:page'>Project Harbor</p><p>The Project Harbor pilot opens on 18 May 2031 in Helsinki. Initial fieldwork lasts three weeks and covers two waterfront sites.</p>",
  );
  const buffer = await sample.pdf();
  await sample.close();
  await page.getByLabel("PDF file").setInputFiles({
    name: "Harbor pilot plan.pdf",
    mimeType: "application/pdf",
    buffer,
  });
  await button("Upload PDF").click();
  await indexed("Harbor pilot plan");
  await page.getByRole("link", { name: "AI Chat" }).click();
  await expect(page.getByText("Explore Harbor pilot plan")).toBeVisible();
  await audit();
  await capture("chat-start");
  const message = page.getByLabel("Message", { exact: true });
  await message.fill(
    "Who coordinates Project Harbor, and when and where does its pilot open? Include team size and fieldwork duration in a short list.",
  );
  await message.press("Enter");
  await expect(button("Stop response")).toBeVisible();
  await expect(page.getByText("Reading sources…")).toBeVisible({
    timeout: 45000,
  });
  const answer = page.locator(".answer");
  await expect(answer).toContainText("Helsinki", { timeout: 50000 });
  await expect(answer).toContainText("Soto");
  await expect(answer).toContainText("2031");
  await expect(button("Copy response")).toBeVisible();
  await audit();
  await capture("chat");
  const pdf = page.getByRole("button", { name: /Harbor pilot plan.*Page 2/ });
  await pdf.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("three weeks");
  await expect(dialog).toContainText("Full passage");
  await audit();
  await capture("chat-preview");
  await page.keyboard.press("Escape");
  await page
    .getByRole("button", { name: /Harbor team notes.*Personal note/ })
    .click();
  await expect(dialog).toContainText("Maya Soto");
  await page.keyboard.press("Escape");
  await button("Rename chat").click();
  await page.getByLabel("Chat title").fill("Harbor fieldwork");
  await button("Save changes").click();
  await expect(
    page.getByRole("heading", { name: "Harbor fieldwork" }),
  ).toBeVisible();
  await page.reload();
  await expect(answer).toContainText("Helsinki");
  await page.setViewportSize({ width: 820, height: 950 });
  await audit();
  await page.setViewportSize({ width: 390, height: 844 });
  await audit();
  await capture("chat-mobile");
  await button("New chat").click();
  await button("Chat history").click();
  await button("Harbor fieldwork").click();
  await expect(pdf).toBeVisible();
  await button("Choose sources, All sources").click();
  await page.getByLabel("Harbor team notes").check();
  await button("Done").click();
  await message.fill("What is the coordinator's salary?");
  await button("Send message").click();
  await expect(answer.last()).toContainText("enough evidence", {
    timeout: 55000,
  });
  await button("Delete chat").click();
  await button("Delete conversation").click();
  await expect(page.getByText("Ask your library")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Ask your library")).toBeVisible();
  await button("Chat history").click();
  await expect(dialog).toContainText("Your conversations will appear here");
  await page.keyboard.press("Escape");
  await page.route("**/api/v1/chat", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: 'data: {"type":"delta","text":"Partial"}\n\ndata: {"type":"error","detail":"Please retry later."}\n\n',
    }),
  );
  await button("Choose sources, All sources").click();
  await page.getByLabel("Harbor pilot plan").check();
  await button("Done").click();
  const sent = page.waitForRequest("**/api/v1/chat");
  await message.fill("Test retry");
  await message.press("Enter");
  await expect(page.getByRole("main").getByRole("alert")).toContainText(
    "Please retry later",
  );
  await expect(message).toHaveValue("Test retry");
  await expect(answer).toHaveCount(0);
  await page.unroute("**/api/v1/chat");
  const markdown = [
    "| Item | Value |",
    "|---|---|",
    "| Days | 21 |",
    "",
    "~~~python",
    "print(21)",
    "~~~",
    "",
    "![unsafe](https://example.com/tracker.png)",
  ].join("\n");
  await page.route("**/api/v1/chat", (route) =>
    route.fulfill({
      contentType: "text/event-stream",
      body: [
        { type: "delta", text: markdown },
        {
          type: "done",
          thread: { id: randomUUID(), title: "Formatting" },
          sources: [],
          suggestions: [],
        },
      ]
        .map((event) => "data: " + JSON.stringify(event) + "\n\n")
        .join(""),
    }),
  );
  const retried = page.waitForRequest("**/api/v1/chat");
  await button("Retry").click();
  const original = (await sent).postDataJSON();
  expect(original.request_id).toBeTruthy();
  expect(original.document_ids).toHaveLength(1);
  expect((await retried).postDataJSON()).toEqual(original);
  await expect(answer).toHaveCount(1);
  await expect(answer.locator("table")).toContainText("Days");
  await expect(answer.locator("pre code.hljs")).toContainText("print(21)");
  await expect(answer.locator("img")).toHaveCount(0);
  await page.evaluate(() => {
    let copied = "";
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async (text: string) => {
          copied = text;
        },
        readText: async () => copied,
      },
    });
  });
  await button("Copy response").click();
  await expect(page.getByText("Copied", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    markdown,
  );
  const docs = await (await context.request.get("/api/v1/documents")).json();
  for (const doc of docs)
    expect(
      (
        await context.request.delete("/api/v1/documents/" + doc.id, {
          headers: { Origin: "http://localhost:3000" },
        })
      ).ok(),
    ).toBeTruthy();
});
