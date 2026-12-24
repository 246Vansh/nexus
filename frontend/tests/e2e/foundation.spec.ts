import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("the SPA starts under the content security policy", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });

  const response = await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Nexus");

  const policy = response?.headers()["content-security-policy"] ?? "";
  expect(policy).toContain("default-src 'self'");
  expect(policy).toContain("frame-ancestors 'none'");
  expect(policy).not.toContain("unsafe-inline");
  expect(problems).toEqual([]);
});

test("the policy blocks an injected inline script", async ({ page }) => {
  await page.goto("/");
  const ran = await page.evaluate(() => {
    const script = document.createElement("script");
    script.textContent = "document.documentElement.dataset.injected = 'yes'";
    document.head.append(script);
    return document.documentElement.dataset.injected === "yes";
  });
  expect(ran).toBe(false);
});

test("the page has no automatically detectable accessibility problems", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(results.violations).toEqual([]);
});

test.describe("with the whole stack", () => {
  test.skip(!process.env.E2E_BASE_URL, "needs the API (E2E_BASE_URL)");

  test("/graphql and /auth reach the API on the same origin", async ({
    request,
  }) => {
    const graphql = await request.post("/graphql", {
      data: { query: "{ ping }" },
    });
    expect(await graphql.json()).toEqual({ data: { ping: "pong" } });

    // Phase 1 has no /auth routes. The API's own 404 proves that the path is forwarded.
    const auth = await request.get("/auth/none");
    expect(auth.status()).toBe(404);
    expect(await auth.json()).toEqual({ detail: "Not Found" });
  });
});
