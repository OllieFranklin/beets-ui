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

test("the page displays the version reported by the real backend", async ({ page, request }) => {
  const version = await fetchBackendVersion(request);

  await page.goto("/");

  await expect(page.getByRole("heading", { level: 1, name: "beets-ui" })).toBeVisible();
  await expect(page.getByTestId("version")).toHaveText(version);
  await expect(page.getByRole("alert")).toHaveCount(0);
});
