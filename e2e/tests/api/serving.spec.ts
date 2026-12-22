import { expect, test } from "@playwright/test";

test("an unknown API path is a JSON 404, not a page", async ({ request }) => {
  const response = await request.get("/api/no-such-endpoint");

  expect(response.status()).toBe(404);
  expect(response.headers()["content-type"]).toBe("application/json");
});
