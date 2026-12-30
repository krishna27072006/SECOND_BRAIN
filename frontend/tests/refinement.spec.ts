import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { audit } from "./audit";

test("Comparison, inline evidence, grouped passages, stop and regenerate", async ({
  page,
  context,
}) => {
  test.setTimeout(210000);
  page.setDefaultTimeout(9000);
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Riley Chen");
  await page.getByLabel("Email address").fill(randomUUID() + "@example.com");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  await button("Create account").click();
  await expect(
    page.getByRole("link", { name: "Knowledge Library" }),
  ).toBeVisible();
  const headers = { Origin: "http://localhost:3000" };
  const docs = "/api/v1/documents";
  const result = await context.request.post(docs + "/notes", {
    headers,
    data: {
      title: "Foundations of intelligent systems",
      body: [
        "Artificial intelligence (AI) is the broad goal of building systems that perform tasks like reasoning, planning or perception. An AI system can use manually written rules. For example, a chess engine can search possible moves using hand-crafted rules and a scoring function. This is a form of AI even when no training data is involved. The system follows explicit instructions.",
        "Machine learning (ML) is a subset of AI. It learns patterns from examples instead of relying only on rules. A spam filter learns from messages labeled spam or legitimate and predicts which new messages to filter. Traditional models often rely on features designed by people, such as the number of suspicious links or unusual words in a message.",
        "Deep learning (DL) is a subset of ML that uses neural networks with many layers. Each layer learns a representation from the previous one. For example, an image classifier might learn edges, then shapes and finally recognize a bicycle. It can learn useful features automatically. Deep networks often need more examples and computing resources than simpler models.",
      ].join("\n\n"),
    },
  });
  expect(result.status()).toBe(202);
  const path = docs + "/" + (await result.json()).id;
  await expect
    .poll(async () => (await (await context.request.get(path)).json()).status, {
      timeout: 50000,
    })
    .toBe("completed");
  await page.goto("/chat");
  const message = page.getByLabel("Message", { exact: true });
  await expect(button("New chat")).toBeEnabled();
  const ask = async (q: string) => {
    await message.fill(q);
    await message.press("Enter");
  };
  await page.route(
    "**/api/v1/chat",
    async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 1300));
      await route.abort().catch(() => {});
    },
    { times: 1 },
  );
  await ask("How are AI, ML and DL different?");
  await button("Stop response").click();
  await expect(message).toHaveValue("How are AI, ML and DL different?");
  await expect(page.locator(".answer")).toHaveCount(0);
  await button("Retry").click();
  const timeout = page.getByRole("alert").filter({ hasText: /timed out/i });
  await expect(button("Regenerate response").or(timeout)).toBeVisible({
    timeout: 65000,
  });
  if (await timeout.isVisible()) {
    await expect(message).toHaveValue("How are AI, ML and DL different?");
    await button("Retry").click();
  }
  await expect(button("Regenerate response")).toBeVisible({ timeout: 65000 });
  await expect(page.locator(".answer table")).toContainText(/learning/i);
  await expect(
    page.getByRole("button", {
      name: /Foundations of intelligent systems Personal note/,
    }),
  ).toHaveCount(1);
  await audit(page);
  const shot = async (name: string) => {
    if (
      process.env.REFINEMENT_SHOTS &&
      (!process.env.PHASE42 || ["comparison", "deeper"].includes(name))
    )
      await page.screenshot({
        path:
          "../docs/screenshots/" +
          (process.env.PHASE42 ? "education-" : "") +
          name +
          ".png",
        animations: "disabled",
      });
  };
  await shot("comparison");
  await button("Citation 1").first().click();
  await expect(page.getByRole("dialog")).toContainText("Full passage");
  await shot("inline-source");
  await button("Close").click();
  const expand = button(
    "Supporting passages for Foundations of intelligent systems",
  );
  await expand.click();
  await expect(
    page.getByRole("button", { name: /\[2\] Personal note/ }),
  ).toBeVisible();
  await shot("passages");
  await page.setViewportSize({ width: 390, height: 844 });
  await audit(page);
  await shot("comparison-mobile");
  await page.setViewportSize({ width: 1440, height: 960 });
  await button("Regenerate response").click();
  await expect(button("Copy response")).toBeVisible({ timeout: 65000 });
  await expect(page.locator(".answer")).toHaveCount(1);
  await page.reload();
  await expect(page.locator(".answer")).toHaveCount(1);
  await ask("give me a dipper explanantion");
  await expect(button("Copy response").nth(1).or(timeout)).toBeVisible({
    timeout: 65000,
  });
  if (await timeout.isVisible()) {
    await expect(message).toHaveValue("give me a dipper explanantion");
    await button("Retry").click();
  }
  await expect(button("Copy response")).toHaveCount(2, { timeout: 65000 });
  const last = page.locator(".answer").last();
  for (const pattern of [
    /\bAI\b|artificial intelligence/i,
    /\bML\b|machine learning/i,
    /\bDL\b|deep learning/i,
  ])
    await expect(last).toContainText(pattern);
  await audit(page);
  await shot("deeper");
  await context.request.delete(path, { headers });
});
