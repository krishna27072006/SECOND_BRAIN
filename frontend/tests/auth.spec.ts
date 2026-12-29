import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("protected dashboard, registration, logout, errors and login", async ({
  page,
}) => {
  const email = randomUUID() + "@example.com",
    password = randomUUID();
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByRole("link", { name: "Create account" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Ada Lovelace");
  const fields = async (value: string) => {
    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(value);
  };
  await fields(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(
    page.getByRole("heading", { name: "Welcome, Ada" }),
  ).toBeVisible();
  await page.reload();
  await page.getByText("View profile").click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await fields(randomUUID());
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "Incorrect" }),
  ).toContainText("Incorrect");
  await fields(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Personal workspace")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByLabel("Open menu").click();
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("dialog")).toContainText(email);
  await page.context().clearCookies();
  await page.reload();
  await expect(page).toHaveURL(/\/login$/);
});

test("expired sessions redirect and login shows pending and offline states", async ({
  page,
  context,
}) => {
  await context.addCookies([
    {
      name: "sb_session",
      value: "invalid",
      url: "http://localhost:3000",
      httpOnly: true,
    },
  ]);
  await page.goto("/dashboard");
  await expect(page.getByText(/session expired/)).toBeVisible();
  await page.getByLabel("Email address").fill("offline@example.com");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/v1/auth/login", async (route) => {
    await gate;
    await route.abort();
  });
  await page.getByRole("button", { name: "Sign in" }).click();
  try {
    await expect(
      page.getByRole("button", { name: /Please wait/ }),
    ).toBeDisabled();
  } finally {
    release();
  }
  await expect(page.getByText(/Unable to connect/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeEnabled();
});
