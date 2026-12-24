import { defineConfig, devices } from "@playwright/test";

// With E2E_BASE_URL the tests use a running stack; without it they start the built app.
const stackUrl = process.env.E2E_BASE_URL;
const localUrl = "http://127.0.0.1:3100";

export default defineConfig({
  testDir: "tests/e2e",
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: "list",
  use: { baseURL: stackUrl ?? localUrl },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  ...(stackUrl
    ? {}
    : {
        webServer: {
          command: "node .output/server/index.mjs",
          url: localUrl,
          env: { HOST: "127.0.0.1", PORT: "3100" },
        },
      }),
});
