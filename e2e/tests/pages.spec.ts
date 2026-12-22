import { expect, test } from "@playwright/test";

// The server answers any path outside /api with the frontend, so each page
// loads directly and on reload, not only when reached from another page.

test("the kit page loads directly and on reload", async ({ page }) => {
  await page.goto("/kit");
  await expect(page.getByRole("heading", { level: 1, name: "Kit" })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Kit" })).toBeVisible();
});

test("an unknown path shows the not-found page, also on reload", async ({ page }) => {
  const response = await page.goto("/no/such/page");
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
  await expect(page.getByText("/no/such/page")).toBeVisible();

  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
});

test("an unknown API path is a JSON 404, not a page", async ({ request }) => {
  const response = await request.get("/api/no-such-endpoint");

  expect(response.status()).toBe(404);
  expect(response.headers()["content-type"]).toBe("application/json");
});
