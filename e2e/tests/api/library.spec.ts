import { expect, test } from "@playwright/test";

import { OFFLINE_IMPORT_TEST_TIMEOUT, OFFLINE_LOOKUP_TIMEOUT } from "./offline-lookup";

// The demo library and inbox defined in backend/tests/seed.py, which
// `just test-e2e` seeds into fresh volumes for each run. The inbox is mounted
// read-only.
//
// The tests in this file run in order, in one worker: the import adds tracks
// to the library the first test reads.
const SEEDED_TRACKS = [
  { id: 1, title: "Airbag", artist: "Radiohead", album: "OK Computer", length: 284 },
  { id: 2, title: "Paranoid Android", artist: "Radiohead", album: "OK Computer", length: 383 },
  { id: 3, title: "Jóga", artist: "Björk", album: "Homogenic", length: 305 },
  { id: 4, title: "Bachelorette", artist: "Björk", album: "Homogenic", length: 312 },
  { id: 5, title: "Hoppípolla", artist: "Sigur Rós", album: "Takk...", length: 268 },
  { id: 6, title: "So What", artist: "Miles Davis", album: "Kind of Blue", length: 562 },
  { id: 7, title: "Hey Jude", artist: "The Beatles", album: null, length: 431 },
];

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
  test.setTimeout(OFFLINE_IMPORT_TEST_TIMEOUT);
  const started = await request.post("/api/import", { data: { folder: INBOX_ALBUM } });
  expect(started.status()).toBe(202);

  await expect
    .poll(
      async () => {
        const status: unknown = await (await request.get("/api/import")).json();
        return status;
      },
      { timeout: OFFLINE_LOOKUP_TIMEOUT },
    )
    .toMatchObject({
      status: "waiting",
      folder: INBOX_ALBUM,
      question: {
        album: 1,
        folders: [INBOX_ALBUM],
        candidates: [],
        lookup_error: expect.any(String),
      },
    });

  const answered = await request.post("/api/import/answer", {
    data: { action: "as_is", album: 1 },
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
