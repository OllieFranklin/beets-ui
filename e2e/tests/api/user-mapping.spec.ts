import { readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

// e2e-app-mapped runs the production image with PUID=1234 and PGID=5678, on
// the demo library in a config volume owned by that user, and imports into a
// new named volume. This runner mounts both volumes read-only at /mapped.
const mappedURL = process.env["E2E_MAPPED_URL"];
if (mappedURL === undefined || mappedURL === "") {
  throw new Error("E2E_MAPPED_URL must be set to the URL of an instance run with PUID and PGID");
}

const MAPPED_USER = { uid: 1234, gid: 5678 };
const INBOX_ALBUM = "Nina Simone - Pastel Blues";

// Every file and folder under `folder`, the folder included.
function walk(folder: string): string[] {
  return [
    folder,
    ...readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
      const path = join(folder, entry.name);
      return entry.isDirectory() ? walk(path) : [path];
    }),
  ];
}

function owner(path: string): { path: string; uid: number; gid: number } {
  const { uid, gid } = statSync(path);
  return { path, uid, gid };
}

// Playwright's own request fixture, pointed at the mapped instance, is disposed
// of after the test.
test.use({ baseURL: mappedURL });

test("an import by an app run with PUID and PGID writes files owned by that user", async ({
  request,
}) => {
  // The lookup fails at once (the MusicBrainz stub, compose.yaml), then the
  // album waits; it is answered with its own tags, and kept in its review.
  const started = await request.post("/api/import", { data: { folder: INBOX_ALBUM } });
  expect(started.status()).toBe(202);
  await expect
    .poll(async () => {
      const status: unknown = await (await request.get("/api/import")).json();
      return status;
    })
    .toMatchObject({
      status: "waiting",
      question: { album: 1, candidates: [], lookup_error: expect.any(String) },
    });
  const answered = await request.post("/api/import/answer", {
    data: { action: "as_is", album: 1, revision: 1 },
  });
  expect(answered.status()).toBe(202);
  // Added to the library, it waits in its review, and is kept.
  await expect
    .poll(async () => {
      const status: unknown = await (await request.get("/api/import")).json();
      return status;
    })
    .toMatchObject({ status: "reviewing", review: { album: 1 } });
  const kept = await request.post("/api/import/answer", { data: { action: "keep", album: 1 } });
  expect(kept.status()).toBe(202);
  await expect
    .poll(async () => {
      const status: unknown = await (await request.get("/api/import")).json();
      return status;
    })
    .toMatchObject({
      status: "finished",
      albums: [{ result: "imported", folders: [INBOX_ALBUM], track_count: 2 }],
    });

  const written = walk("/mapped/music");
  // The folder itself, artist and album folders, and the two tracks.
  expect(written.length).toBeGreaterThanOrEqual(5);
  expect(written.map(owner)).toStrictEqual(written.map((path) => ({ path, ...MAPPED_USER })));
  expect(owner("/mapped/config/library.db")).toStrictEqual({
    path: "/mapped/config/library.db",
    ...MAPPED_USER,
  });
});
