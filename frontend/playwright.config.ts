import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests: a real browser against the whole platform (nginx, API, Postgres)
 * running in Docker. Read-only and never ask the LLM, so they also run against your
 * own data. In CI the database is filled by backend/tests/e2e_seed.py.
 *
 *   E2E_BASE_URL=http://localhost:8080 npm run e2e
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:8080",
    locale: "pt-BR",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
});
