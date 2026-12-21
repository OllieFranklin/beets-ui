import { expect, test } from "@playwright/test";

// The demo library defined in backend/tests/seed.py, which `just test-e2e`
// seeds into a fresh volume for each run.
const SEEDED_TRACKS = [
  { id: 1, title: "Airbag", artist: "Radiohead", album: "OK Computer", length: 284 },
  { id: 2, title: "Paranoid Android", artist: "Radiohead", album: "OK Computer", length: 383 },
  { id: 3, title: "Jóga", artist: "Björk", album: "Homogenic", length: 305 },
  { id: 4, title: "Bachelorette", artist: "Björk", album: "Homogenic", length: 312 },
  { id: 5, title: "Hoppípolla", artist: "Sigur Rós", album: "Takk...", length: 268 },
  { id: 6, title: "So What", artist: "Miles Davis", album: "Kind of Blue", length: 562 },
  { id: 7, title: "Hey Jude", artist: "The Beatles", album: null, length: 431 },
];

test("the API serves the seeded library's tracks", async ({ request }) => {
  const response = await request.get("/api/tracks");

  expect(response.status()).toBe(200);
  const tracks: unknown = await response.json();
  expect(tracks).toEqual(SEEDED_TRACKS);
});
