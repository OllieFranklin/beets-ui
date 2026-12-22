import { defineConfig, devices } from "@playwright/test";

// The application under test is started separately (see `just test-e2e`).
// Tests never start or own the server, so they can target any instance.
const baseURL = process.env["E2E_BASE_URL"];
if (baseURL === undefined || baseURL === "") {
  throw new Error("E2E_BASE_URL must be set to the URL of a running beets-ui instance");
}

export default defineConfig({
  testDir: "tests",
  forbidOnly: true,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL,
    trace: "retain-on-failure",
  },
  // Browser tests run at a phone's width and a desktop's. Screenshot
  // baselines are per width: tests/<file>-snapshots/<name>-<project>-linux.png.
  // Tests in tests/api/ use only the API, where width means nothing, and run
  // once: some change the server's state, so a second run would conflict.
  projects: [
    { name: "api", testMatch: "api/**/*.spec.ts" },
    {
      name: "narrow",
      testIgnore: "api/**",
      use: { ...devices["Desktop Chrome"], viewport: { width: 360, height: 800 } },
    },
    {
      name: "wide",
      testIgnore: "api/**",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } },
    },
  ],
});
