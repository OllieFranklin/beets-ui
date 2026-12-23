import { expect, test } from "@playwright/test";

import { SEEDED_TRACKS } from "./seeded-library";

// How the page writes a length: m:ss. No seeded track is an hour long.
function length(seconds: number): string {
  return `${String(Math.floor(seconds / 60))}:${String(seconds % 60).padStart(2, "0")}`;
}

test("the library page lists every seeded track, by role", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Library" })).toBeVisible();
  const table = page.getByRole("table", { name: "Tracks" });

  for (const track of SEEDED_TRACKS) {
    const row = table
      .getByRole("row")
      .filter({ has: page.getByRole("cell", { name: track.title, exact: true }) });
    const cells = row.getByRole("cell");
    await expect(cells).toHaveCount(4);
    // A missing album is read as "none".
    const expected = [track.title, track.artist, track.album ?? "none", length(track.length)];
    for (const [index, name] of expected.entries()) {
      await expect(cells.nth(index)).toHaveAccessibleName(name);
      await expect(cells.nth(index)).toBeVisible();
    }
  }

  await expect(page.getByRole("columnheader")).toHaveText(["Title", "Artist", "Album", "Length"]);
});

test("the library page doesn't scroll sideways", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("cell", { name: "Paranoid Android", exact: true })).toBeVisible();

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
});
