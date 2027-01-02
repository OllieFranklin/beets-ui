import { expect, test } from "@playwright/test";

import { whileImporting } from "./shared-imports";

// The demo inbox (backend/tests/seed.py), read-only. The api project imports
// Pastel Blues and import.spec.ts ten more, so each width imports an album of
// its own here, and stops its import once it waits (shared-imports.ts).
const ALBUMS = [
  "Massive Attack - Mezzanine",
  "Nina Simone - Pastel Blues",
  "Portishead - Dummy",
  "Sigur Rós - Ágætis byrjun",
  "The Velvet Underground - Loaded",
  "Yo La Tengo - Painful",
  "Young Marble Giants - Colossal Youth",
  "Zero 7 - Simple Things",
  "Zola Jesus - Conatus",
  "Zola Jesus - Stridulum",
  "Zola Jesus - Taiga",
  "Zomby - Dedication",
];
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

test("choosing an album with the keyboard and pressing Import starts its import, which can be stopped", async ({
  page,
}, testInfo) => {
  const album = albumFor(testInfo.project.name);
  await whileImporting(async () => {
    await page.goto("/inbox");
    const item = page.getByRole("treeitem").filter({ hasText: album });

    await item.focus();
    await page.keyboard.press("Enter");
    await expect(item).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText(`${album}: 1 album`)).toBeVisible();

    await page.getByRole("button", { name: "Import" }).click();
    await expect(page).toHaveURL(/\/import$/);

    // The album waits once its lookup has failed (the MusicBrainz stub).
    await expect(page.getByRole("heading", { level: 2, name: album })).toBeVisible();
    await page.getByRole("button", { name: "Stop the import" }).click();

    await expect(
      page.getByText(
        `The import of ${album} was stopped. Albums imported before it stay in the library.`,
      ),
    ).toBeVisible();
  });

  // The page stops polling once the import has ended, so it keeps showing it.
  await expect(page.getByText("The import was stopped", { exact: true })).toBeVisible();
});
