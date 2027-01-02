import { expect, type Page, test } from "@playwright/test";

import { whileImporting } from "./shared-imports";

// The demo inbox (backend/tests/seed.py). Each width imports an album no other
// test imports (shared-imports.ts), and adds it to the library with its files'
// own tags: e2e-app's MusicBrainz stub fails every lookup, so no release is
// ever offered.
const imported: Partial<Record<string, { folder: string; tracks: string[] }>> = {
  narrow: { folder: "Massive Attack - Mezzanine", tracks: ["Angel", "Teardrop"] },
  wide: {
    folder: "The Beatles - The Beatles",
    tracks: ["Back in the U.S.S.R.", "Dear Prudence", "Birthday"],
  },
};

function albumFor(project: string): { folder: string; tracks: string[] } {
  const album = imported[project];
  if (album === undefined) {
    throw new Error(`No album to import for the ${project} project`);
  }
  return album;
}

test("the import page loads directly, and is linked from the header", async ({ page }) => {
  await page.goto("/");

  await page
    .getByRole("navigation", { name: "Pages" })
    .getByRole("link", { name: "Import" })
    .click();

  await expect(page).toHaveURL(/\/import$/);
  await expect(page.getByRole("heading", { level: 1, name: "Import" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Import" })).toBeVisible();
});

test("an album imported from the inbox with its files' own tags, after its release ID fails to look up, shown with nothing changed and without scrolling sideways, joins the library", async ({
  page,
}, testInfo) => {
  const { folder, tracks } = albumFor(testInfo.project.name);
  await whileImporting(async () => {
    await page.goto("/inbox");
    await page.getByRole("treeitem").filter({ hasText: folder }).first().click();

    await page.getByRole("button", { name: "Import 1 album" }).click();
    await expect(page).toHaveURL(/\/import$/);

    // The stub fails the lookup at once, so the import is running only for a
    // moment: the component tests show the running state.
    await expect(page.getByRole("heading", { level: 2, name: folder })).toBeVisible();
    await expect(page.getByText(/Looking the album up failed \(\w+\)/)).toBeVisible();
    // With no release offered, the files' own tags are the one option, chosen.
    await expect(page.getByRole("radio", { name: /The files' own tags/ })).toBeChecked();
    // Its detail: the files' own tags, with nothing changed.
    await expect(
      page.getByText("Adding the album with its files' own tags changes nothing:"),
    ).toBeVisible();
    const files = page.getByRole("table", { name: "Files and the tracks they become" });
    for (const title of tracks) {
      await expect(files.getByRole("cell", { name: title, exact: true })).toBeVisible();
    }
    await expect(page.getByRole("table", { name: "The album's tags" })).toBeVisible();
    await expect(page.getByText("changed", { exact: true })).toHaveCount(0);
    // Looking it up by release ID fails at once too, and the album still
    // waits with its own tags.
    await page
      .getByLabel("MusicBrainz release link or ID")
      .fill("https://musicbrainz.org/release/f5093c06-23e3-404f-aeaa-40f72885ee3a");
    await page.getByRole("button", { name: "Look up" }).click();
    await expect(page.getByText(/That release ID couldn't be looked up \(\w+\)/)).toBeVisible();
    await expect(page.getByRole("radio", { name: /The files' own tags/ })).toBeChecked();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, "the page scrolls sideways").toBe(0);
    await page.getByRole("button", { name: "Add to library" }).click();

    // Added, it waits in its review. Its files were copied unchanged, so every
    // tag is unchanged, and hidden until asked for.
    await expect(page.getByText(/This album is now in your library/)).toBeVisible();
    await expect(page.getByRole("heading", { level: 3, name: "The album's tags" })).toBeVisible();
    await expect(page.getByRole("table")).toHaveCount(0);
    await page.getByRole("button", { name: "Show unchanged tags" }).click();
    const albumTags = page.getByRole("table", { name: "The album's tags" });
    await expect(albumTags.getByRole("cell", { name: "unchanged" }).first()).toBeVisible();
    await expect(page.getByRole("cell", { name: "changed", exact: true })).toHaveCount(0);
    for (const title of tracks) {
      await expect(page.getByRole("cell", { name: title, exact: true })).toHaveCount(2);
    }
    const reviewOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(reviewOverflow, "the review scrolls sideways").toBe(0);
    await page.getByRole("button", { name: "Keep" }).click();

    await expect(page.getByText(`The import of ${folder} has finished.`)).toBeVisible();
    await expect(
      page.getByText(`With its files' own tags · ${String(tracks.length)} tracks`),
    ).toBeVisible();
  });

  await page
    .getByRole("navigation", { name: "Pages" })
    .getByRole("link", { name: "Library" })
    .click();
  const table = page.getByRole("table", { name: "Tracks" });
  for (const title of tracks) {
    await expect(table.getByRole("cell", { name: title, exact: true })).toBeVisible();
  }
  await expect(page.getByRole("heading", { level: 1, name: "Library" })).toBeVisible();
});

// Imported twice at each width, so the second import finds the first in the
// library. No other test imports these albums.
const importedTwice: Partial<Record<string, { folder: string; name: string; tracks: string[] }>> = {
  narrow: {
    folder: "The Velvet Underground - Loaded",
    name: "The Velvet Underground – Loaded",
    tracks: ["Who Loves the Sun", "Sweet Jane"],
  },
  wide: {
    folder: "Yo La Tengo - Painful",
    name: "Yo La Tengo – Painful",
    tracks: ["Big Day Coming", "From a Motel 6"],
  },
};

function albumTwiceFor(project: string): { folder: string; name: string; tracks: string[] } {
  const album = importedTwice[project];
  if (album === undefined) {
    throw new Error(`No album to import twice for the ${project} project`);
  }
  return album;
}

// How long each look waits for the tracks before scrolling on.
const LOOK_TIMEOUT = 500;

/**
 * Expects the library page to list `count` tracks titled `title`. Its table is
 * virtual, drawing only the rows near the screen, and lists tracks in the
 * order they were added, after those of other tests, so this scrolls down
 * half a screen at a time until the tracks are drawn. Tracks added together
 * are next to each other, well within the rows drawn around the screen.
 */
async function expectInLibrary(page: Page, title: string, count: number): Promise<void> {
  const cells = page
    .getByRole("table", { name: "Tracks" })
    .getByRole("cell", { name: title, exact: true });
  await expect(async () => {
    await page.evaluate(() => {
      window.scrollBy(0, window.innerHeight / 2);
    });
    await expect(cells).toHaveCount(count, { timeout: LOOK_TIMEOUT });
  }).toPass();
}

test("an album imported again shows the one already in the library, and Keep both adds it beside it", async ({
  page,
}, testInfo) => {
  const { folder, name, tracks } = albumTwiceFor(testInfo.project.name);

  async function importFromInbox(): Promise<void> {
    await page.goto("/inbox");
    await page.getByRole("treeitem").filter({ hasText: folder }).first().click();
    await page.getByRole("button", { name: "Import 1 album" }).click();
    await expect(page.getByRole("heading", { level: 2, name: folder })).toBeVisible();
  }

  await whileImporting(async () => {
    await importFromInbox();
    await expect(
      page.getByRole("heading", { level: 3, name: "Already in the library" }),
    ).toHaveCount(0);
    await page.getByRole("button", { name: "Add to library" }).click();
    await page.getByRole("button", { name: "Keep" }).click();
    await expect(page.getByText(`The import of ${folder} has finished.`)).toBeVisible();

    await importFromInbox();
    await expect(
      page.getByRole("heading", { level: 3, name: "Already in the library" }),
    ).toBeVisible();
    const compared = page.getByRole("table", {
      name: "The album already in the library and the one being imported",
    });
    await expect(compared.getByRole("columnheader", { name: "In the library" })).toBeAttached();
    await expect(compared.getByRole("columnheader", { name: "Being imported" })).toBeAttached();
    const add = page.getByRole("button", { name: "Add to library" });
    await expect(add).toBeDisabled();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, "the page scrolls sideways").toBe(0);

    await page.getByRole("radio", { name: /Keep both/ }).click();
    await add.click();
    await expect(
      page.getByText(`It was added beside ${name}, already in the library.`),
    ).toBeVisible();
    await page.getByRole("button", { name: "Keep" }).click();

    await expect(page.getByText(`The import of ${folder} has finished.`)).toBeVisible();
    await expect(page.getByText(`Kept beside ${name}`)).toBeVisible();
  });

  await page
    .getByRole("navigation", { name: "Pages" })
    .getByRole("link", { name: "Library" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Library" })).toBeVisible();
  for (const title of tracks) {
    await expectInLibrary(page, title, 2);
  }
  await expect(page.getByRole("table", { name: "Tracks" })).toBeVisible();
});

// Edited before it is added at each width. No other test imports these albums.
const edited: Partial<Record<string, { folder: string; album: string; track: string }>> = {
  narrow: {
    folder: "Young Marble Giants - Colossal Youth",
    album: "Colossal Youth",
    track: "Include Me Out",
  },
  wide: { folder: "Zero 7 - Simple Things", album: "Simple Things", track: "Polaris" },
};

function editedFor(project: string): { folder: string; album: string; track: string } {
  const album = edited[project];
  if (album === undefined) {
    throw new Error(`No album to edit for the ${project} project`);
  }
  return album;
}

test("an album's own tags edited before it is added show in the comparison, and it joins the library with them", async ({
  page,
}, testInfo) => {
  const { folder, album, track } = editedFor(testInfo.project.name);
  const newAlbum = `${album} (Remastered)`;
  const newTrack = `${track} (Edit)`;

  await whileImporting(async () => {
    await page.goto("/inbox");
    await page.getByRole("treeitem").filter({ hasText: folder }).first().click();
    await page.getByRole("button", { name: "Import 1 album" }).click();
    await expect(page.getByRole("heading", { level: 2, name: folder })).toBeVisible();
    await expect(page.getByRole("radio", { name: /The files' own tags/ })).toBeChecked();

    await page.getByRole("button", { name: "Edit tags" }).click();
    await expect(page.getByLabel("Album title")).toHaveValue(album);
    await page.getByLabel("Album title").fill(newAlbum);
    const title = page.getByRole("textbox", { name: `Title of ${folder}/02 ${track}.mp3` });
    await expect(title).toHaveValue(track);
    await title.fill(newTrack);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, "the page scrolls sideways").toBe(0);
    await page.getByRole("button", { name: "Save edits" }).click();

    await expect(
      page.getByText("Adding the album with its files' own tags, as you edited them, would store:"),
    ).toBeVisible();
    const tags = page.getByRole("table", { name: "The album's tags" });
    await expect(
      tags.getByRole("cell").filter({ hasText: newAlbum }).filter({ hasText: "changed" }),
    ).toBeVisible();
    const files = page.getByRole("table", { name: "Files and the tracks they become" });
    await expect(
      files.getByRole("cell").filter({ hasText: newTrack }).filter({ hasText: "changed" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Add to library" }).click();

    // Added, it waits in its review, whose copies have the edits written in.
    await expect(page.getByText(/This album is now in your library/)).toBeVisible();
    await expect(
      page
        .getByRole("table", { name: "The album's tags" })
        .getByRole("row")
        .filter({ hasText: newAlbum })
        .filter({ hasText: "changed" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Keep" }).click();

    await expect(page.getByText(`The import of ${folder} has finished.`)).toBeVisible();
    await expect(page.getByText(/With its files' own tags, as you edited them/)).toBeVisible();
  });

  await page
    .getByRole("navigation", { name: "Pages" })
    .getByRole("link", { name: "Library" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Library" })).toBeVisible();
  await expectInLibrary(page, newTrack, 1);
  const row = page
    .getByRole("table", { name: "Tracks" })
    .getByRole("row")
    .filter({ has: page.getByRole("cell", { name: newTrack, exact: true }) });
  await expect(row.getByRole("cell", { name: newAlbum, exact: true })).toBeVisible();
});

// Removed in its review at each width. No other test imports these albums.
const removed: Partial<Record<string, { folder: string; name: string; tracks: string[] }>> = {
  narrow: {
    folder: "Zola Jesus - Conatus",
    name: "Zola Jesus – Conatus",
    tracks: ["Vessel", "Hikikomori"],
  },
  wide: {
    folder: "Zola Jesus - Stridulum",
    name: "Zola Jesus – Stridulum",
    tracks: ["Night", "Trust Me"],
  },
};

function albumRemovedFor(project: string): { folder: string; name: string; tracks: string[] } {
  const album = removed[project];
  if (album === undefined) {
    throw new Error(`No album to remove for the ${project} project`);
  }
  return album;
}

/**
 * Expects the library page to list no track titled `title`. Its table is
 * virtual (see `expectInLibrary`), so this looks at every part of it, half a
 * screen at a time, from the top to the bottom of the page.
 */
async function expectNotInLibrary(page: Page, title: string): Promise<void> {
  const cells = page
    .getByRole("table", { name: "Tracks" })
    .getByRole("cell", { name: title, exact: true });
  await page.evaluate(() => {
    window.scrollTo(0, 0);
  });
  for (;;) {
    await expect(cells).toHaveCount(0);
    const atBottom = await page.evaluate(() => {
      const bottom = window.scrollY + window.innerHeight >= document.body.scrollHeight - 1;
      window.scrollBy(0, window.innerHeight / 2);
      return bottom;
    });
    if (atBottom) {
      return;
    }
  }
}

test("an album removed in its review leaves the library, and stays in the inbox", async ({
  page,
}, testInfo) => {
  const { folder, name, tracks } = albumRemovedFor(testInfo.project.name);

  await whileImporting(async () => {
    await page.goto("/inbox");
    await page.getByRole("treeitem").filter({ hasText: folder }).first().click();
    await page.getByRole("button", { name: "Import 1 album" }).click();
    await expect(page.getByRole("heading", { level: 2, name: folder })).toBeVisible();
    await expect(page.getByText(/you review its tags, and can still remove it/)).toBeVisible();
    await page.getByRole("button", { name: "Add to library" }).click();

    await expect(page.getByRole("heading", { level: 2, name })).toBeVisible();
    await page.getByRole("button", { name: "Remove from library" }).click();
    const dialog = page.getByRole("alertdialog", { name: `Remove ${name} from the library?` });
    await expect(dialog.getByText(/The originals stay in the inbox/)).toBeVisible();
    await dialog.getByRole("button", { name: "Remove from library" }).click();

    await expect(page.getByText(`The import of ${folder} has finished.`)).toBeVisible();
    await expect(page.getByText(/Removed from the library in its review/)).toBeVisible();
  });

  await page
    .getByRole("navigation", { name: "Pages" })
    .getByRole("link", { name: "Library" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Library" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Tracks" })).toBeVisible();
  for (const title of tracks) {
    await expectNotInLibrary(page, title);
  }

  await page.goto("/inbox");
  await expect(page.getByRole("treeitem").filter({ hasText: folder })).not.toHaveCount(0);
});

// Edited in its review at each width. No other test imports these albums.
const editedInReview: Partial<Record<string, { folder: string; file: string; title: string }>> = {
  narrow: { folder: "Zomby - Ultra", file: "01 Reflection.flac", title: "Reflection" },
  wide: { folder: "Zomby - Dedication", file: "01 Witch Hunt.mp3", title: "Witch Hunt" },
};

function albumEditedInReviewFor(project: string): { folder: string; file: string; title: string } {
  const album = editedInReview[project];
  if (album === undefined) {
    throw new Error(`No album to edit in its review for the ${project} project`);
  }
  return album;
}

test("a title edited in an album's review is in the library once the album is kept", async ({
  page,
}, testInfo) => {
  const { folder, file, title } = albumEditedInReviewFor(testInfo.project.name);
  const newTitle = `${title} (Corrected)`;

  await whileImporting(async () => {
    await page.goto("/inbox");
    await page.getByRole("treeitem").filter({ hasText: folder }).first().click();
    await page.getByRole("button", { name: "Import 1 album" }).click();
    await expect(page.getByRole("heading", { level: 2, name: folder })).toBeVisible();
    await page.getByRole("button", { name: "Add to library" }).click();

    await page.getByRole("button", { name: `Edit the tags of ${file}` }).click();
    const field = page.getByRole("textbox", { name: `title of ${file}`, exact: true });
    await expect(field).toHaveValue(title);
    await field.fill(newTitle);
    await expect(page.getByText("1 unsaved edit", { exact: true })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, "the review scrolls sideways").toBe(0);
    await page.getByRole("button", { name: "Save edits and keep" }).click();

    await expect(page.getByText(`The import of ${folder} has finished.`)).toBeVisible();
    await expect(page.getByText(/Edited in its review/)).toBeVisible();
  });

  await page
    .getByRole("navigation", { name: "Pages" })
    .getByRole("link", { name: "Library" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Library" })).toBeVisible();
  await expectInLibrary(page, newTitle, 1);
  await expect(
    page.getByRole("table", { name: "Tracks" }).getByRole("cell", { name: newTitle, exact: true }),
  ).toBeVisible();
});
