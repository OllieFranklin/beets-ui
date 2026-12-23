import { expect, test } from "@playwright/test";

import { SEEDED_TRACKS } from "../seeded-library";
import { SHARED_IMPORT_TEST_TIMEOUT, startWhenFree, waitingAlbum } from "../shared-imports";

// The tests in this file run in order, in one worker: the import adds tracks
// to the library the first test reads. The inbox is mounted read-only. The
// inbox page's tests import on this server too (shared-imports.ts).
const INBOX_ALBUM = "Nina Simone - Pastel Blues";

test("the API serves the seeded library's tracks", async ({ request }) => {
  const response = await request.get("/api/tracks");

  expect(response.status()).toBe(200);
  const tracks: unknown = await response.json();
  expect(tracks).toStrictEqual(SEEDED_TRACKS);
});

test("an inbox album imported through the API joins the library", async ({ request }) => {
  // e2e-app has no outside network (compose.yaml), so the MusicBrainz lookup
  // fails, after Beets' retries. The failure is reported on the album's
  // question, and the album is imported with its files' own tags.
  test.setTimeout(SHARED_IMPORT_TEST_TIMEOUT);
  await startWhenFree(request, INBOX_ALBUM);

  const album = await waitingAlbum(request, INBOX_ALBUM);
  const waiting: unknown = await (await request.get("/api/import")).json();
  expect(waiting).toMatchObject({
    question: { album, candidates: [], lookup_error: expect.any(String) },
  });

  const answered = await request.post("/api/import/answer", {
    data: { action: "as_is", album },
  });
  expect(answered.status()).toBe(202);

  await expect
    .poll(async () => {
      const status: unknown = await (await request.get("/api/import")).json();
      return status;
    })
    .toMatchObject({
      status: "finished",
      folder: INBOX_ALBUM,
      albums: [{ result: "imported", folders: [INBOX_ALBUM], tags: "own", track_count: 2 }],
    });

  const response = await request.get("/api/tracks");
  expect(response.status()).toBe(200);
  const tracks: unknown = await response.json();
  expect(tracks).toStrictEqual([
    ...SEEDED_TRACKS,
    expect.objectContaining({
      title: "Be My Husband",
      artist: "Nina Simone",
      album: "Pastel Blues",
    }),
    expect.objectContaining({
      title: "Nobody Knows You When You're Down and Out",
      artist: "Nina Simone",
      album: "Pastel Blues",
    }),
  ]);
});
