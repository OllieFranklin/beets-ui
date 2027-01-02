import { expect, test } from "@playwright/test";

import { whileImporting } from "./shared-imports";

// The demo inbox (backend/tests/seed.py), read-only. The api project imports
// Pastel Blues and import.spec.ts ten more, so each width imports albums of
// its own here (shared-imports.ts): one whose import it stops once it waits, and
// two it imports together and skips.
const ALBUMS = [
  "Massive Attack - Mezzanine",
  "Nina Simone - Pastel Blues",
  "Portishead - Dummy",
  "Sigur Rós - Ágætis byrjun",
  "The Velvet Underground - Loaded",
  "Yo La Tengo - Painful",
  "Young Marble Giants - Colossal Youth",
  "Zero 7 - Simple Things",
  "Zola Jesus - Arkhon",
  "Zola Jesus - Conatus",
  "Zola Jesus - Okovi",
  "Zola Jesus - Stridulum",
  "Zola Jesus - Taiga",
  "Zola Jesus - Versions",
  "Zomby - Dedication",
  "Zomby - Ultra",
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

test("a multi-disc album is one row, and ticking folders ticks their albums", async ({ page }) => {
  await page.goto("/inbox");
  const tree = page.getByRole("tree", { name: "Inbox folders" });
  const whiteAlbum = tree.getByRole("treeitem").filter({ hasText: WHITE_ALBUM });
  await expect(whiteAlbum).toHaveCount(1);
  const inbox = tree.getByRole("treeitem", { level: 1 });
  await expect(page.getByText("Tick an album above.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Import 0 albums" })).toBeDisabled();

  await inbox.click();

  await expect(inbox).toHaveAttribute("aria-checked", "true");
  await expect(whiteAlbum).toHaveAttribute("aria-checked", "true");
  await expect(
    page.getByRole("button", { name: `Import ${String(ALBUMS.length + 1)} albums` }),
  ).toBeEnabled();

  await whiteAlbum.click();

  await expect(whiteAlbum).toHaveAttribute("aria-checked", "false");
  await expect(inbox).toHaveAttribute("aria-checked", "mixed");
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
    await expect(item).toHaveAttribute("aria-checked", "true");
    await expect(page.getByText("1 album,")).toBeVisible();

    await page.getByRole("button", { name: "Import 1 album" }).click();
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

// Two at each width, in the inbox's order. No other test imports them.
const importedTogether: Partial<Record<string, [string, string]>> = {
  narrow: ["Zola Jesus - Arkhon", "Zola Jesus - Okovi"],
  wide: ["Zola Jesus - Taiga", "Zola Jesus - Versions"],
};

function albumsFor(project: string): [string, string] {
  const albums = importedTogether[project];
  if (albums === undefined) {
    throw new Error(`No albums to import together for the ${project} project`);
  }
  return albums;
}

test("two albums ticked in the inbox are asked about in turn, in one import", async ({
  page,
}, testInfo) => {
  const [first, second] = albumsFor(testInfo.project.name);
  await whileImporting(async () => {
    await page.goto("/inbox");
    // Ticked out of order: the import asks in the inbox's order.
    await page.getByRole("treeitem").filter({ hasText: second }).click();
    await page.getByRole("treeitem").filter({ hasText: first }).click();
    await expect(page.getByText("2 albums, 4 tracks, asked about in this order:")).toBeVisible();
    await page.getByRole("button", { name: "Import 2 albums" }).click();
    await expect(page).toHaveURL(/\/import$/);

    await expect(page.getByRole("heading", { level: 2, name: first })).toBeVisible();
    await page.getByRole("button", { name: "Skip this album" }).click();
    await expect(page.getByRole("heading", { level: 2, name: second })).toBeVisible();
    await page.getByRole("button", { name: "Skip this album" }).click();

    await expect(page.getByText("The import of 2 albums has finished.")).toBeVisible();
  });

  // The page stops polling once the import has ended, so it keeps showing it.
  for (const album of [first, second]) {
    await expect(page.getByText(album, { exact: true })).toBeVisible();
  }
  await expect(page.getByText("Skipped by your answer")).toHaveCount(2);
});
