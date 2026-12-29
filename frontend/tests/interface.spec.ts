import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

function luminance(rgb: string) {
  const channels = rgb
    .match(/\d+/g)!
    .slice(0, 3)
    .map((value) => {
      const n = Number(value) / 255;
      return n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4;
    });
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}

test("visible registration text, focus, error and browser autofill", async ({
  page,
}) => {
  await page.goto("/register");
  const field = page.getByLabel("Name", { exact: true });
  await field.fill("Jordan Taylor");
  await expect(field).toBeFocused();
  const styles = () =>
    field.evaluate((el) => {
      const css = getComputedStyle(el);
      return {
        fill: css.webkitTextFillColor,
        caret: css.caretColor,
        bg: css.backgroundColor,
        placeholder: getComputedStyle(el, "::placeholder").webkitTextFillColor,
      };
    });
  const colors = await styles();
  for (const foreground of [colors.fill, colors.caret, colors.placeholder]) {
    expect(
      (luminance(foreground) + 0.05) / (luminance(colors.bg) + 0.05),
    ).toBeGreaterThan(4.5);
  }
  await field.evaluate((el) => el.setAttribute("aria-invalid", "true"));
  expect((await styles()).fill).toBe(colors.fill);
  await field.evaluate((el) => {
    el.removeAttribute("aria-invalid");
    el.setAttribute("disabled", "");
  });
  const disabled = await styles();
  expect(
    (luminance(disabled.fill) + 0.05) / (luminance(disabled.bg) + 0.05),
  ).toBeGreaterThan(4.5);
  await field.evaluate((el) => el.removeAttribute("disabled"));
  await field.fill("");
  const cdp = await page.context().newCDPSession(page);
  const { root } = await cdp.send("DOM.getDocument");
  const { nodeId } = await cdp.send("DOM.querySelector", {
    nodeId: root.nodeId,
    selector: "input[name=name]",
  });
  const { node } = await cdp.send("DOM.describeNode", { nodeId });
  await cdp.send("Autofill.enable");
  await cdp.send("Autofill.trigger", {
    fieldId: node.backendNodeId,
    address: {
      fields: [
        { name: "NAME_FULL", value: "Jordan Taylor" },
        { name: "EMAIL_ADDRESS", value: "jordan@example.com" },
      ],
    },
  });
  await expect(field).toHaveValue("Jordan Taylor");
  expect(await field.evaluate((el) => el.matches(":autofill"))).toBeTruthy();
  expect((await styles()).fill).toBe(colors.fill);
});

test("responsive navigation, keyboard controls, motion preferences and loading", async ({
  page,
}) => {
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Alex Morgan");
  await page.getByLabel("Email address").fill(randomUUID() + "@example.com");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  await page.getByRole("button", { name: "Create account" }).click();
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  await button("Collapse sidebar").click();
  await expect(page.locator("aside")).toHaveCSS("width", "69px");
  await expect(page.locator("aside")).toHaveCSS("transition-property", "width");
  await button("Expand sidebar").click();
  await expect(page.locator("aside")).toHaveCSS("width", "236px");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(page.locator("aside")).toHaveCSS("transition-duration", "0s");
  await expect(page.locator("main")).toHaveCSS("animation-name", "none");
  await page.getByRole("button", { name: /^New note/ }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: /^New note/ })).toBeFocused();
  await page.keyboard.press("Control+k");
  await expect(page.getByLabel("Search library")).toBeFocused();
  await button("Newest first").click();
  await page.keyboard.press("Escape");
  await expect(button("Newest first")).toBeFocused();
  await page.getByLabel("Search library").fill("paper");
  await button("Notes").click();
  await expect(page.getByLabel("Search library")).toHaveValue("paper");
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 820 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    if (width < 1024) {
      await button("Open menu").click();
      await expect(
        page.getByRole("dialog", { name: "Navigation" }),
      ).toBeVisible();
      await page.keyboard.press("Escape");
    }
  }
  await page.route("**/api/v1/documents", (route) => route.abort());
  await page.reload();
  await expect(page.getByText("Could not load the library.")).toBeVisible();
  await page.unroute("**/api/v1/documents");
  await button("Try again").click();
  await expect(page.getByText("Start your library")).toBeVisible();
});
