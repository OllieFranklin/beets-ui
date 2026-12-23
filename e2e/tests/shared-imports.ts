import { expect, type APIRequestContext } from "@playwright/test";

import { OFFLINE_IMPORT_TEST_TIMEOUT, OFFLINE_LOOKUP_TIMEOUT } from "./api/offline-lookup";

// Three tests import on e2e-app, the server every project shares: the api
// project's import of Pastel Blues, and the inbox page's at each width. One
// import runs at a time, so each starts once the server refuses no more, and
// the inbox page's tests stop theirs once it waits, so that nothing they
// start stays in the way or reaches the library. Album numbers count across
// every import since the server started, so a test reads its album's number
// from its own question.

/** How long a test may wait for the other two imports, each one lookup long. */
export const OTHER_IMPORTS_TIMEOUT = 2 * OFFLINE_LOOKUP_TIMEOUT;

/** The whole test, for an import on e2e-app that may wait for the others. */
export const SHARED_IMPORT_TEST_TIMEOUT = OTHER_IMPORTS_TIMEOUT + OFFLINE_IMPORT_TEST_TIMEOUT;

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
    expect(status).toMatchObject({ status: "waiting", folder, question: { folders: [folder] } });
    album = questionAlbum(status);
  }).toPass({ timeout: OFFLINE_LOOKUP_TIMEOUT });
  if (album === undefined) {
    throw new Error("The waiting import's question has no album number");
  }
  return album;
}

/** Starts importing `folder` through the API, once no other import runs. */
export async function startWhenFree(request: APIRequestContext, folder: string): Promise<void> {
  await expect(async () => {
    const started = await request.post("/api/import", { data: { folder } });
    expect(started.status()).toBe(202);
  }).toPass({ timeout: OTHER_IMPORTS_TIMEOUT });
}
