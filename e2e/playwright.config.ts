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
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
