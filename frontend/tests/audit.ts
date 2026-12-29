import { expect, type Page } from "@playwright/test";
export async function audit(page: Page) {
  await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
  await page.evaluate(async () => {
    await Promise.allSettled(
      document
        .getAnimations()
        .filter((a) => a.effect?.getTiming().iterations !== Infinity)
        .map((a) => a.finished),
    );
  });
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
}
