import { type APIRequestContext, expect, test } from "@playwright/test";

async function fetchBackendVersion(request: APIRequestContext): Promise<string> {
  const response = await request.get("/api/health");
  expect(response.ok()).toBe(true);
  const body: unknown = await response.json();
  if (typeof body !== "object" || body === null || !("version" in body)) {
    throw new Error(`Unexpected /api/health body: ${JSON.stringify(body)}`);
  }
  const { version } = body;
  if (typeof version !== "string") {
    throw new Error(`Unexpected version in /api/health: ${JSON.stringify(version)}`);
  }
  return version;
}

// The version is in the header every page shares.
const pages = [
  { name: "the library page", path: "/" },
  { name: "another page", path: "/kit" },
];

for (const { name, path } of pages) {
  test.describe(name, () => {
    test("shows the version reported by the real backend", async ({ page, request }) => {
      const version = await fetchBackendVersion(request);

      await page.goto(path);

      const header = page.getByRole("banner");
      await expect(header).toContainText("beets-ui");
      await expect(header.getByTestId("version")).toHaveText(version);
    });
  });
}
