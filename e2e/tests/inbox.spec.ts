import { expect, test } from "@playwright/test";

import { OTHER_IMPORTS_TIMEOUT, SHARED_IMPORT_TEST_TIMEOUT, waitingAlbum } from "./shared-imports";

// The demo inbox (backend/tests/seed.py), read-only. The api project imports
// Pastel Blues, so each width imports an album of its own, and stops its
// import once it waits, so the library stays as seeded (shared-imports.ts).
const ALBUMS = ["Nina Simone - Pastel Blues", "Portishead - Dummy", "Sigur Rós - Ágætis byrjun"];
const WHITE_ALBUM = "The Beatles - The Beatles";
const imported: Partial<Record<string, string>> = {
  narrow: "Portishead - Dummy",
  wide: "Sigur Rós - Ágætis byrjun",
};

function albumFor(project: string): string {
  const album = imported[project];
  if (album === undefined) {
    throw new Error(`No album to import for the ${project} project`);
  }
  return album;
}

test("the header links to the inbox, and marks the page shown", async ({ page }) => {
  await page.goto("/");
  const links = page.getByRole("navigation", { name: "Pages" });
  await expect(links.getByRole("link", { name: "Library" })).toHaveAttribute(
    "aria-current",
    "page",
  );

  await links.getByRole("link", { name: "Inbox" }).click();

  await expect(page).toHaveURL(/\/inbox$/);
  await expect(page.getByRole("heading", { level: 1, name: "Inbox" })).toBeVisible();
  await expect(links.getByRole("link", { name: "Inbox" })).toHaveAttribute("aria-current", "page");
  await expect(links.getByRole("link", { name: "Library" })).not.toHaveAttribute(
    "aria-current",
    "page",
  );
});

test("the inbox page shows the demo albums, and doesn't scroll sideways", async ({ page }) => {
  await page.goto("/inbox");
  const tree = page.getByRole("tree", { name: "Inbox folders" });

  for (const album of [...ALBUMS, WHITE_ALBUM]) {
    await expect(tree.getByRole("treeitem").filter({ hasText: album })).toBeVisible();
  }
  await expect(tree.getByRole("treeitem").filter({ hasText: WHITE_ALBUM }).first()).toContainText(
    "Album · 3 tracks · FLAC, MP3 · 2 discs (CD1, CD2)",
  );

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
});

test("a multi-disc album is one row, and the inbox itself can't be chosen", async ({ page }) => {
  await page.goto("/inbox");
  const tree = page.getByRole("tree", { name: "Inbox folders" });
  await expect(tree.getByRole("treeitem").filter({ hasText: WHITE_ALBUM })).toHaveCount(1);
  const inbox = tree.getByRole("treeitem", { level: 1 });

  await inbox.click();

  await expect(inbox).toHaveAttribute("aria-selected", "false");
  await expect(page.getByText("Choose a folder above.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Import" })).toBeDisabled();
});

test("choosing an album with the keyboard and pressing Import starts its import", async ({
  page,
  request,
}, testInfo) => {
  test.setTimeout(SHARED_IMPORT_TEST_TIMEOUT);
  const album = albumFor(testInfo.project.name);
  await page.goto("/inbox");
  const item = page.getByRole("treeitem").filter({ hasText: album });

  await item.focus();
  await page.keyboard.press("Enter");
  await expect(item).toHaveAttribute("aria-selected", "true");
  await expect(page.getByText(`${album}: 1 album`)).toBeVisible();

  // Another project's import may still run: Import is refused until it ends.
  await expect(async () => {
    await page.getByRole("button", { name: "Import" }).click();
    await expect(page.getByText(`The import of ${album} has started.`)).toBeVisible();
  }).toPass({ timeout: OTHER_IMPORTS_TIMEOUT });

  const status: unknown = await (await request.get("/api/import")).json();
  expect(status).toMatchObject({ folder: album });

  const number = await waitingAlbum(request, album);
  const stopped = await request.post("/api/import/answer", {
    data: { action: "stop", album: number },
  });
  expect(stopped.status()).toBe(202);
  await expect
    .poll(async () => {
      const ended: unknown = await (await request.get("/api/import")).json();
      return ended;
    })
    .toMatchObject({ status: "stopped", folder: album, albums: [{ result: "not_imported" }] });
});
