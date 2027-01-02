import { mkdir, rmdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { expect, type APIRequestContext } from "@playwright/test";

// Fifteen tests import on e2e-app, the server every project shares, each an
// album of its own, or two, from the demo inbox: the api project's import of
// Pastel Blues, and at each width the inbox page's (stopped once it waits), its
// import of two albums in one go (both skipped), the import page's (added to
// the library with its files' own tags, and kept in
// its review), the import page's of an album twice (the second time kept
// beside the first), the import page's of an album whose tags are edited
// before it is added, the import page's of an album removed in its review,
// and the import page's of an album edited in its review.
//
// One import runs at a time, and GET /api/import reports only the latest, so
// a test that read its import's result while another test started the next
// one would see the other's. So each test holds a lock from starting its
// import until it has seen how it ended (`whileImporting`). Every worker runs
// in the one e2e container, so the lock is a folder in its temporary
// directory: creating a folder is atomic. Album numbers count across every
// import since the server started, so a test reads its album's number from
// its own question.
//
// Each lookup fails at once (the MusicBrainz stub, compose.yaml), so these
// waits are short, and fit in Playwright's default test timeout. A lookup
// that reached musicbrainz.org instead would take 30 s and fail the test.

const IMPORT_LOCK = join(tmpdir(), "beets-ui-e2e-import.lock");

/**
 * Runs `importing`, which imports on e2e-app and sees the import end, once no
 * other test is importing there, and keeps other tests from importing there
 * until it is done.
 */
export async function whileImporting(importing: () => Promise<void>): Promise<void> {
  await expect(async () => {
    await mkdir(IMPORT_LOCK);
  }).toPass({ intervals: [100] });
  try {
    await importing();
  } finally {
    await rmdir(IMPORT_LOCK);
  }
}

/** The number of the album an import's status asks about, if it waits. */
function questionAlbum(status: unknown): number | undefined {
  if (typeof status !== "object" || status === null || !("question" in status)) {
    return undefined;
  }
  const { question } = status;
  if (typeof question !== "object" || question === null || !("album" in question)) {
    return undefined;
  }
  return typeof question.album === "number" ? question.album : undefined;
}

/** The number of the album `folder`'s import asks about, once it waits. */
export async function waitingAlbum(request: APIRequestContext, folder: string): Promise<number> {
  let album: number | undefined;
  await expect(async () => {
    const status: unknown = await (await request.get("/api/import")).json();
    expect(status).toMatchObject({
      status: "waiting",
      chosen: [folder],
      question: { folders: [folder] },
    });
    album = questionAlbum(status);
  }).toPass();
  if (album === undefined) {
    throw new Error("The waiting import's question has no album number");
  }
  return album;
}

/** Starts importing the album in `folder` through the API, once no other import runs. */
export async function startWhenFree(request: APIRequestContext, folder: string): Promise<void> {
  await expect(async () => {
    const started = await request.post("/api/import", { data: { albums: [folder] } });
    expect(started.status()).toBe(202);
  }).toPass();
}
