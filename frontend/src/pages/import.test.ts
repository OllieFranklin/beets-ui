import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";

import type {
  AlbumName,
  AlbumQuestion,
  AlbumResult,
  ExistingAlbum,
  Candidate,
  ImportStatus,
  InterruptedAlbum,
  MatchDetail,
} from "../queries/imports";
import { createQueryClient } from "../queries/client";
import { RUNNING_POLL_INTERVAL } from "../queries/imports";
import {
  failToConnect,
  json,
  mountWithQueries,
  neverRespond,
  respondTo,
  routerAt,
} from "../testing";
import ImportPage from "./import.vue";

enableAutoUnmount(afterEach);
afterEach(() => {
  vi.useRealTimers();
});

const FOLDER = "Downloads";
const PASTEL = `${FOLDER}/Nina Simone - Pastel Blues`;
const DUMMY = `${FOLDER}/Portishead - Dummy`;
const WHITE = `${FOLDER}/The Beatles - The Beatles`;
const AGAETIS = `${FOLDER}/Sigur Rós - Ágætis byrjun`;

const IMPORTED: Extract<AlbumResult, { result: "imported" }> = {
  result: "imported",
  folders: [PASTEL],
  tags: "candidate",
  edited: false,
  album_id: 8,
  track_count: 2,
  left_out: [{ path: `${PASTEL}/cover.jpg`, reason: "not_audio" }],
  duplicates: null,
};

const MYSTERONS = `${DUMMY}/01 Mysterons.flac`;

function kept<Value>(value: Value | null) {
  return { before: value, after: value, changed: false };
}

function changed<Value>(before: Value | null, after: Value | null) {
  return { before, after, changed: true };
}

const OWN_TAGS: MatchDetail = {
  album_tags: [
    { tag: "albumartist", ...kept("Portishead") },
    { tag: "album", ...kept("Dummy") },
    { tag: "label", ...kept(null) },
  ],
  files: [
    {
      path: MYSTERONS,
      disc: kept(null),
      track: kept(1),
      title: kept("Mysterons"),
      artist: kept("Portishead"),
      length: 306,
      track_length: null,
    },
  ],
  tracks_without_file: [],
  files_without_track: [],
};

const BEST: MatchDetail = {
  album_tags: [
    { tag: "albumartist", ...kept("Portishead") },
    { tag: "album", ...kept("Dummy") },
    { tag: "label", ...changed(null, "Go! Beat") },
  ],
  files: [
    {
      path: MYSTERONS,
      disc: changed(null, 1),
      track: kept(1),
      title: kept("Mysterons"),
      artist: kept("Portishead"),
      length: 306,
      track_length: 305,
    },
  ],
  tracks_without_file: [{ disc: 1, track: 2, title: "Sour Times", length: 254 }],
  files_without_track: [],
};

const POOR: MatchDetail = {
  album_tags: [
    { tag: "albumartist", ...changed("Portishead", null) },
    { tag: "album", ...changed("Dummy", "Roseland NYC Live") },
    { tag: "label", ...kept(null) },
  ],
  files: [],
  tracks_without_file: [],
  files_without_track: [MYSTERONS],
};

const POOR_CANDIDATE: Candidate = {
  artist: null,
  album: null,
  year: null,
  track_count: 3,
  match: 40,
  data_source: null,
  label: null,
  country: null,
  media: null,
  catalog_number: null,
  // A penalty a plugin adds, which beets-ui has no words for.
  penalties: [{ name: "plugin_mood", value: 60 }],
  detail: POOR,
  duplicates: [],
  origin: "lookup",
};

const QUESTION: AlbumQuestion = {
  album: 3,
  revision: 1,
  folders: [DUMMY],
  left_out: [
    { path: `${DUMMY}/02 Sour Times`, reason: "no_extension" },
    { path: `${DUMMY}/03 Strangers.wav`, reason: "mp3_in_wav" },
  ],
  candidates: [
    {
      artist: "Portishead",
      album: "Dummy",
      year: 1994,
      track_count: 11,
      match: 92.5,
      data_source: "MusicBrainz",
      label: "Go! Beat",
      country: "GB",
      media: "CD",
      catalog_number: "828 522-2",
      penalties: [
        { name: "missing_tracks", value: 5.0 },
        { name: "tracks", value: 2.5 },
      ],
      detail: BEST,
      duplicates: [],
      origin: "lookup",
    },
    POOR_CANDIDATE,
  ],
  own_tags: OWN_TAGS,
  own_tags_edited: false,
  own_tags_duplicates: [],
  formats: ["FLAC"],
  lookup_error: null,
  kept: null,
};

const running: ImportStatus = {
  status: "running",
  chosen: [FOLDER],
  albums: [],
  left_out: [],
  looking_up: null,
  editing: null,
  saving: null,
};

function waiting(question: Partial<AlbumQuestion> = {}): ImportStatus {
  return {
    status: "waiting",
    chosen: [FOLDER],
    albums: [IMPORTED],
    left_out: [],
    question: { ...QUESTION, ...question },
  };
}

// One album of each result, and a file in no album.
const ENDED: Pick<ImportStatus & { status: "finished" }, "chosen" | "albums" | "left_out"> = {
  chosen: [FOLDER],
  albums: [
    IMPORTED,
    { ...IMPORTED, folders: [DUMMY], tags: "own", track_count: 1, left_out: [] },
    { result: "skipped_duplicate", folders: [WHITE], left_out: [] },
    { result: "skipped", folders: [AGAETIS], left_out: [] },
    { result: "not_imported", folders: [`${FOLDER}/Unread`], left_out: [] },
    { result: "not_found", folders: [`${FOLDER}/Moved`], left_out: [] },
    { result: "removed", folders: [`${FOLDER}/Removed`], left_out: [], replaced: [] },
    {
      result: "removed",
      folders: [`${FOLDER}/Replacing`],
      left_out: [],
      replaced: [{ album_id: 4, album_artist: "Portishead", album: "Dummy" }],
    },
    {
      result: "failed",
      folders: [`${FOLDER}/Gone`],
      left_out: [],
      failure: "album_gone",
      in_library: false,
      album_id: null,
      files_left: [],
      replaced: [],
    },
    {
      result: "failed",
      folders: [`${FOLDER}/Unreviewed`],
      left_out: [],
      failure: "review_unavailable",
      in_library: true,
      album_id: 7,
      files_left: [],
      replaced: [],
    },
    {
      result: "failed",
      folders: [`${FOLDER}/Kept`],
      left_out: [],
      failure: "removal_failed",
      in_library: true,
      album_id: 8,
      files_left: [],
      replaced: [],
    },
    {
      result: "failed",
      folders: [`${FOLDER}/Left`],
      left_out: [],
      failure: "removal_failed",
      in_library: false,
      album_id: null,
      files_left: [
        { path: "A/B/01.flac", reason: "not_deleted", error: "PermissionError: Permission denied" },
        { path: "A/B/02.mp3", reason: "outside_music", error: null },
        { path: null, reason: "outside_music", error: null },
      ],
      replaced: [{ album_id: 4, album_artist: "Portishead", album: "Dummy" }],
    },
  ],
  left_out: [{ path: `${FOLDER}/Scans/front.jpg`, reason: "not_audio" }],
};

const INTERRUPTED: InterruptedAlbum = {
  album_artist: "Nina Simone",
  album: "Pastel Blues",
  cleanup: "done",
  folders: [PASTEL],
  leftover_folders: ["Nina Simone/Pastel Blues"],
  message: null,
  replaced: [],
};

type Sent = unknown[];

/**
 * Answers GET /api/import with each of `statuses` in turn, then the last
 * again, and POST /api/import/answer with `answered`. Returns the answers
 * sent, and how many times the status was fetched.
 */
function serve(
  statuses: (() => Response)[],
  answered: () => Promise<Response> = () => Promise.resolve(json(running, 202)()),
): { sent: Sent; fetches: () => number } {
  const sent: Sent = [];
  let fetches = 0;
  respondTo(async (request) => {
    const { pathname } = new URL(request.url);
    if (request.method === "GET" && pathname === "/api/import") {
      const response = statuses[Math.min(fetches, statuses.length - 1)];
      fetches += 1;
      if (response === undefined) {
        throw new Error("No status to serve");
      }
      return response();
    }
    if (request.method === "POST" && pathname === "/api/import/answer") {
      sent.push(await request.json());
      return answered();
    }
    throw new Error(`Unexpected request: ${request.method} ${pathname}`);
  });
  return { sent, fetches: () => fetches };
}

/**
 * Mounts the page without waiting for anything it fetches, with `queryClient`
 * for a test that loads the status again itself.
 */
async function mountUnsettled(queryClient = createQueryClient()): Promise<VueWrapper> {
  return mountWithQueries(ImportPage, { queryClient, router: await routerAt("/import") });
}

/** Mounts the page, with `queryClient` for a test that loads the status again itself. */
async function mountPage(queryClient = createQueryClient()): Promise<VueWrapper> {
  const wrapper = await mountUnsettled(queryClient);
  await flushPromises();
  return wrapper;
}

async function show(status: ImportStatus | null): Promise<VueWrapper> {
  serve([json(status)]);
  return mountPage();
}

/** The buttons that act, leaving out the options (Reka UI's radios are buttons). */
function buttons(wrapper: VueWrapper) {
  return wrapper.findAll("button:not([role=radio])");
}

function button(wrapper: VueWrapper, name: string) {
  const [first] = buttons(wrapper).filter((each) => each.text() === name);
  if (first === undefined) {
    throw new Error(`No button ${name}`);
  }
  return first;
}

function options(wrapper: VueWrapper) {
  return wrapper.findAll("[role=radio]");
}

/** Chooses the option at `index`: a release, or last, the files' own tags. */
async function choose(wrapper: VueWrapper, index: number): Promise<void> {
  await options(wrapper)[index]?.trigger("click");
  await flushPromises();
}

function statuses(wrapper: VueWrapper): string[] {
  return wrapper.findAll("[role=status]").map((each) => each.text());
}

describe("the import page", () => {
  it("says it is loading until the server responds", async () => {
    neverRespond();

    const wrapper = mountWithQueries(ImportPage, { router: await routerAt("/import") });

    expect(wrapper.get("[role=status]").text()).toBe("Loading the import…");
  });

  it("says when the server can't be reached", async () => {
    failToConnect();

    const wrapper = await mountPage();

    expect(wrapper.get("[role=alert]").text()).toContain("Couldn't reach the server.");
  });

  it("says when no import has run, and links to the inbox", async () => {
    const wrapper = await show(null);

    expect(wrapper.text()).toContain("No import has run since beets-ui started.");
    expect(wrapper.get("a").attributes("href")).toBe("/inbox");
  });

  it("says a running import is working, with the albums finished so far", async () => {
    const wrapper = await show({ ...running, albums: [IMPORTED] });

    expect(wrapper.get("[role=status]").text()).toBe(
      `Importing ${FOLDER}: looking up or saving an album…`,
    );
    expect(wrapper.text()).toContain("Finished so far");
    expect(wrapper.text()).toContain(`Imported${PASTEL}With the release's tags · 2 tracks`);
    expect(buttons(wrapper)).toHaveLength(0);
  });

  it("shows a waiting album's folders, its files left out, collapsed, and its releases best first as options", async () => {
    const wrapper = await show(waiting());

    expect(wrapper.get("h2").text()).toBe(DUMMY);
    const leftOut = wrapper.get("details");
    expect(leftOut.get("summary").text()).toBe("2 files left out");
    expect(leftOut.attributes("open")).toBeUndefined();
    expect(leftOut.text()).toContain(`${DUMMY}/03 Strangers.wav: MP3 audio in a WAV file`);
    expect(statuses(wrapper)).toContain(
      "Nothing has been written yet. Choose the release these files are, or their own tags, then add the album to the library. Once it's added, you review its tags, and can still remove it.",
    );
    expect(wrapper.get("[role=radiogroup]").attributes("aria-label")).toBe(
      "Releases, best match first",
    );
    expect(options(wrapper).map((option) => option.text())).toEqual([
      "92.5% matchPortishead – Dummy1994 · 11 tracks · Go! Beat · GB · CD · 828 522-2 · MusicBrainz",
      "40.0% matchUnknown artist – Unknown albumNo year · 3 tracks · Unknown source",
      "The files' own tags Don't use a release: add the album with the tags its files already have.",
    ]);
    expect(options(wrapper).map((option) => option.attributes("aria-checked"))).toEqual([
      "true",
      "false",
      "false",
    ]);
    expect(buttons(wrapper).map((each) => each.text())).toEqual([
      "Skip this album",
      "Stop the import",
      "Add to library",
      "Search",
      "Look up",
      "Rescan files",
    ]);
    expect(wrapper.text()).toContain("Finished so far");
    expect(wrapper.text()).toContain(PASTEL);
  });

  it("says when no release was found, and offers the files' own tags, chosen", async () => {
    const wrapper = await show(waiting({ candidates: [] }));

    expect(wrapper.text()).toContain("No release was found for this album.");
    expect(options(wrapper)).toHaveLength(1);
    expect(options(wrapper)[0]?.text()).toContain("The files' own tags");
    expect(options(wrapper)[0]?.attributes("aria-checked")).toBe("true");
  });

  it("explains a failed lookup, and that the files' own tags can still be used", async () => {
    const wrapper = await show(waiting({ candidates: [], lookup_error: "ConnectionError" }));

    expect(statuses(wrapper)).toContain(
      "Looking the album up failed (ConnectionError), so no releases are offered. Its files' own tags can still be used, or skip it and import it again later.",
    );
    expect(wrapper.text()).not.toContain("No release was found");
  });

  it("shows every album's result and the files in no album once an import has finished", async () => {
    const wrapper = await show({ status: "finished", ...ENDED });

    expect(wrapper.get("[role=status]").text()).toBe(`The import of ${FOLDER} has finished.`);
    const text = wrapper.text();
    for (const expected of [
      `Imported${PASTEL}With the release's tags · 2 tracks1 file left out`,
      `Imported${DUMMY}With its files' own tags · 1 track`,
      `Already in the library${WHITE}Skipped: the library has an album by this artist with this title`,
      `Skipped${AGAETIS}Skipped by your answer`,
      `Not imported${FOLDER}/UnreadThe import was stopped`,
      `Not found${FOLDER}/MovedThe inbox changed after the import started, and this album was no longer there as you chose it, so you weren't asked about it. Look for it in the inbox again`,
      `Removed${FOLDER}/RemovedRemoved from the library in its review; its originals are still in the inbox`,
      `Removed${FOLDER}/ReplacingRemoved from the library in its review; its originals are still in the inbox · Portishead – Dummy, which it replaced, is gone`,
      `Failed${FOLDER}/UnreviewedAdded to the library, but its review couldn't be shown. It is still in the library`,
      `Failed${FOLDER}/GoneIt had already left the library when you removed it, so none of its files were deleted. They may still be in the music folder`,
      `Failed${FOLDER}/KeptRemoving it failed. It is still in the library, and none of its files were deleted`,
      `Failed${FOLDER}/LeftRemoved from the library, but not all its files were deleted. Left in the music folder: A/B/01.flac (PermissionError: Permission denied), A/B/02.mp3 (outside the music folder, through a link), a file outside the music folder (outside the music folder, through a link) · Portishead – Dummy, which it replaced, is gone`,
      "1 file in no album",
    ]) {
      expect(text).toContain(expected);
    }
    expect(buttons(wrapper)).toHaveLength(0);
    expect(wrapper.get("a").attributes("href")).toBe("/inbox");
  });

  it("says a stopped import was stopped, with every album's result", async () => {
    const wrapper = await show({ status: "stopped", ...ENDED });

    expect(wrapper.get("[role=status]").text()).toBe(
      `The import of ${FOLDER} was stopped. Albums imported before it stay in the library.`,
    );
    expect(wrapper.text()).toContain(`Not imported${FOLDER}/Unread`);
  });

  it("shows why an import failed, with the albums finished before it", async () => {
    const wrapper = await show({
      status: "failed",
      ...ENDED,
      message: "OSError: No space left on device",
      interrupted: null,
    });

    expect(wrapper.get("[role=alert]").text()).toBe(
      `The import of ${FOLDER} failed. Details: OSError: No space left on device`,
    );
    expect(wrapper.text()).toContain(`Imported${PASTEL}With the release's tags`);
    expect(wrapper.text()).not.toContain("The album being saved");
  });

  it("shows the cleanup of the album a failed import was saving", async () => {
    const wrapper = await show({
      status: "failed",
      ...ENDED,
      message: "OSError: No space left on device",
      interrupted: INTERRUPTED,
    });

    const text = wrapper.text();
    expect(text).toContain("The album being saved");
    expect(text).toContain("Nina Simone – Pastel Blues");
    expect(text).toContain(
      "beets-ui removed it from the library, with the files it had copied into the music folder.",
    );
    expect(text).toContain(`To import it again, import its folders in the inbox:${PASTEL}`);
    expect(text).toContain("may hold a copy cut off half-way. They were left as they are:");
    expect(text).toContain("Nina Simone/Pastel Blues");
  });

  it("shows an album a restart interrupted, and why its cleanup failed", async () => {
    const wrapper = await show({
      status: "interrupted",
      interrupted: {
        album_artist: null,
        album: null,
        cleanup: "failed",
        folders: [],
        leftover_folders: [],
        message: "The record could not be read; moved it to import-saving.json.1.invalid.",
        replaced: [],
      },
    });

    const text = wrapper.text();
    expect(text).toContain(
      "beets-ui restarted while an import was saving this album, so it was cleaned up.",
    );
    expect(text).toContain("An album Beets hadn't added to the library yet");
    expect(text).toContain(
      "Cleaning it up failed, so it may still be in the library. Details: The record could not be read; moved it to import-saving.json.1.invalid.",
    );
    expect(text).toContain("its folders in the inbox aren't known");
    expect(text).not.toContain("cut off half-way");
    expect(text).not.toContain("Finished so far");
  });

  it("keeps the import shown when fetching it again fails", async () => {
    let fetches = 0;
    respondTo(() => {
      fetches += 1;
      return Promise.resolve(fetches === 1 ? json(waiting())() : json({ unexpected: true }, 502)());
    });
    const wrapper = await mountPage();

    await button(wrapper, "Skip this album").trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("The server failed (HTTP 502) without saying why.");
    expect(wrapper.get("h2").text()).toBe(DUMMY);
  });
});

describe("what the chosen option would store", () => {
  // Each row's cells as assistive technology reads them: without the column
  // labels a narrow screen shows, and with a missing value as "none".
  function table(wrapper: VueWrapper, label: string): string[] {
    return wrapper
      .get(`[role=table][aria-label="${label}"]`)
      .findAll("[role=row]")
      .slice(1)
      .map((row) =>
        row
          .findAll("[role=cell]")
          .map((cell) => {
            const read = cell.element.cloneNode(true);
            if (!(read instanceof Element)) {
              throw new Error("A cell is not an element");
            }
            for (const hidden of read.querySelectorAll("[aria-hidden=true]")) {
              hidden.remove();
            }
            return read.textContent.replace(/\s+/g, " ").trim();
          })
          .join(" | "),
      );
  }

  function tables(wrapper: VueWrapper): (string | undefined)[] {
    return wrapper.findAll("[role=table]").map((each) => each.attributes("aria-label"));
  }

  it("shows the best release's penalties in words, and its tags and files with changes marked", async () => {
    const wrapper = await show(waiting());

    expect(wrapper.text()).toContain("Adding the album with this release would store:");
    expect(table(wrapper, "Penalties, largest first")).toEqual([
      "tracks with no file | 5.0",
      "the tracks' titles, numbers and lengths | 2.5",
    ]);
    expect(table(wrapper, "The album's tags")).toEqual([
      "Album artist | Portishead",
      "Album | Dummy",
      "Label | none → Go! Beat changed",
    ]);
    expect(table(wrapper, "Files and the tracks they become")).toEqual([
      `${MYSTERONS} | none → 1 changed | 1 | Mysterons | Portishead | 5:06 | 5:05`,
    ]);
    expect(table(wrapper, "Tracks on the release with no file")).toEqual([
      "1 | 2 | Sour Times | 4:14",
    ]);
    expect(wrapper.text()).not.toContain("Files the release has no track for");
  });

  it("shows another release's detail once it is chosen, with a penalty it has no words for as it is", async () => {
    const wrapper = await show(waiting());

    await choose(wrapper, 1);

    expect(table(wrapper, "Penalties, largest first")).toEqual(["plugin_mood | 60.0"]);
    expect(table(wrapper, "The album's tags")).toEqual([
      "Album artist | Portishead → none changed",
      "Album | Dummy → Roseland NYC Live changed",
      "Label | none",
    ]);
    expect(wrapper.text()).toContain(
      `Files the release has no track forThese aren't imported with this release.${MYSTERONS}`,
    );
    expect(tables(wrapper)).not.toContain("Tracks on the release with no file");
  });

  it("shows the files' own tags with nothing changed, and no penalties", async () => {
    const wrapper = await show(waiting());

    await choose(wrapper, 2);

    expect(wrapper.text()).toContain("Adding the album with its files' own tags changes nothing:");
    expect(tables(wrapper)).toEqual(["The album's tags", "Files and the tracks they become"]);
    expect(table(wrapper, "Files and the tracks they become")).toEqual([
      `${MYSTERONS} | none | 1 | Mysterons | Portishead | 5:06`,
    ]);
    expect(wrapper.text()).not.toContain("changed");
  });

  it("says a perfect match has no penalties", async () => {
    const [best] = QUESTION.candidates;
    if (best === undefined) {
      throw new Error("No candidate");
    }
    const wrapper = await show(waiting({ candidates: [{ ...best, match: 100, penalties: [] }] }));

    expect(wrapper.text()).toContain("A perfect match: nothing counts against it.");
    expect(tables(wrapper)).not.toContain("Penalties, largest first");
  });
});

describe("answering the album an import waits on", () => {
  it.each([
    ["Skip this album", { action: "skip", album: 3 }],
    ["Stop the import", { action: "stop", album: 3 }],
  ])("%s sends that answer, then shows the import as it is now", async (name, expected) => {
    const { sent, fetches } = serve([json(waiting()), json(running)]);
    const wrapper = await mountPage();

    await button(wrapper, name).trigger("click");
    await flushPromises();

    expect(sent).toEqual([expected]);
    expect(fetches()).toBe(2);
    expect(wrapper.get("[role=status]").text()).toBe(
      `Importing ${FOLDER}: looking up or saving an album…`,
    );
  });

  it.each([
    [
      "the best release, chosen to begin with",
      null,
      { action: "apply", album: 3, revision: 1, candidate: 0 },
    ],
    [
      "another release, by its index in the question",
      1,
      { action: "apply", album: 3, revision: 1, candidate: 1 },
    ],
    ["the files' own tags", 2, { action: "as_is", album: 3, revision: 1 }],
  ])("Add to library adds %s", async (_, option, expected) => {
    const { sent, fetches } = serve([json(waiting()), json(running)]);
    const wrapper = await mountPage();
    if (option !== null) {
      await choose(wrapper, option);
    }

    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();

    expect(sent).toEqual([expected]);
    expect(fetches()).toBe(2);
  });

  it("chooses the best release again when the next album waits", async () => {
    const { sent } = serve([
      json(waiting()),
      json(waiting({ album: 4, folders: [WHITE], left_out: [] })),
    ]);
    const wrapper = await mountPage();
    await choose(wrapper, 2);

    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();

    expect(wrapper.get("h2").text()).toBe(WHITE);
    expect(options(wrapper).map((option) => option.attributes("aria-checked"))).toEqual([
      "true",
      "false",
      "false",
    ]);

    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();

    expect(sent).toEqual([
      { action: "as_is", album: 3, revision: 1 },
      { action: "apply", album: 4, revision: 1, candidate: 0 },
    ]);
  });

  it("can't give another answer while one is being sent", async () => {
    const { sent } = serve([json(waiting())], () => new Promise<never>(() => undefined));
    const wrapper = await mountPage();

    await button(wrapper, "Skip this album").trigger("click");
    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();

    expect(sent).toEqual([{ action: "skip", album: 3 }]);
    for (const each of [...buttons(wrapper), ...options(wrapper)]) {
      expect(each.attributes("disabled")).toBeDefined();
    }
    expect(statuses(wrapper)).toContain("Sending the answer…");
  });

  it.each([
    [
      "not_waiting",
      409,
      "Nothing waits for an answer any more: it may have been answered in another tab. The import is shown as it is now.",
    ],
    [
      "album_not_current",
      409,
      "That album no longer waits for an answer: it may have been answered in another tab. The import is shown as it is now.",
    ],
    [
      "candidate_not_found",
      404,
      "That release is no longer offered for the album. The import is shown as it is now: choose again.",
    ],
  ])(
    "shows why %s refused the answer, and fetches the import again",
    async (code, status, message) => {
      const { fetches } = serve([json(waiting()), json({ status: "finished", ...ENDED })], () =>
        Promise.resolve(json({ error: code, message: "Refused." }, status)()),
      );
      const wrapper = await mountPage();

      await button(wrapper, "Add to library").trigger("click");
      await flushPromises();

      expect(fetches()).toBe(2);
      expect(wrapper.get("[role=alert]").text()).toBe(message);
      expect(wrapper.text()).toContain(`The import of ${FOLDER} has finished.`);
    },
  );
});

describe("following a running import", () => {
  async function advance(intervals: number): Promise<void> {
    for (let count = 0; count < intervals; count += 1) {
      await vi.advanceTimersByTimeAsync(RUNNING_POLL_INTERVAL);
    }
    await nextTick();
  }

  it.each([
    ["waits", waiting()],
    ["has ended", { status: "finished", ...ENDED } satisfies ImportStatus],
  ])("polls while it runs, and stops once it %s", async (_, after: ImportStatus) => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    const { fetches } = serve([json(running), json(running), json(after)]);
    const wrapper = mountWithQueries(ImportPage, { router: await routerAt("/import") });
    await vi.advanceTimersByTimeAsync(0);
    expect(fetches()).toBe(1);

    await advance(2);
    expect(fetches()).toBe(3);
    expect(wrapper.text()).not.toContain("looking up or saving");

    await advance(5);
    expect(fetches()).toBe(3);
  });
});

describe("an album already in the library", () => {
  const EXISTING: ExistingAlbum = {
    album_id: 5,
    album_artist: "Portishead",
    album: "Dummy",
    year: 1994,
    track_count: 11,
    formats: ["MP3"],
    added: "2025-03-14T12:00:00Z",
  };

  // The best release and the files' own tags would duplicate it; the other
  // release would not.
  function withDuplicates(revision = 1): ImportStatus {
    const [best, poor] = QUESTION.candidates;
    if (best === undefined || poor === undefined) {
      throw new Error("The question has two releases");
    }
    return waiting({
      revision,
      candidates: [{ ...best, duplicates: [EXISTING] }, poor],
      own_tags_duplicates: [EXISTING],
    });
  }

  function decisions(wrapper: VueWrapper) {
    return wrapper.findAll(
      "[role=radiogroup][aria-label='What to do with the album already in the library'] [role=radio]",
    );
  }

  async function decide(wrapper: VueWrapper, name: string): Promise<void> {
    const [decision] = decisions(wrapper).filter((each) => each.text().startsWith(name));
    if (decision === undefined) {
      throw new Error(`No choice ${name}`);
    }
    await decision.trigger("click");
    await flushPromises();
  }

  /** The confirm dialog, which Reka UI renders at the end of the document. */
  function dialog(): HTMLElement | null {
    return document.body.querySelector("[role=alertdialog]");
  }

  async function pressInDialog(name: string): Promise<void> {
    const [pressed] = [...(dialog()?.querySelectorAll("button") ?? [])].filter(
      (each) => each.textContent.trim() === name,
    );
    if (pressed === undefined) {
      throw new Error(`No button ${name} in the dialog`);
    }
    pressed.click();
    await flushPromises();
  }

  it("is shown next to the album being imported, and Add to library waits for a choice", async () => {
    const wrapper = await show(withDuplicates());

    expect(wrapper.text()).toContain(
      "The library already has an album by this artist with this title. Choose whether to replace it or keep both. To leave this album out, skip it.",
    );
    const table = wrapper.get(
      "[role=table][aria-label='The album already in the library and the one being imported']",
    );
    expect(table.findAll("[role=columnheader]").map((each) => each.text())).toEqual([
      "Detail",
      "In the library",
      "Being imported",
    ]);
    const rows = table.findAll("[role=row]").slice(1);
    expect(rows.map((row) => row.findAll("[role=cell]").map((cell) => cell.text()))).toEqual([
      ["DetailAlbum artist", "In the libraryPortishead", "Being importedPortishead"],
      ["DetailAlbum", "In the libraryDummy", "Being importedDummy"],
      ["DetailYear", "In the library1994", "Being imported—none"],
      ["DetailTracks", "In the library11 tracks", "Being imported1 track"],
      ["DetailFormats", "In the libraryMP3", "Being importedFLAC"],
      ["DetailAdded", "In the library14 Mar 2025", "Being importedNot yet"],
    ]);
    expect(decisions(wrapper).map((each) => each.attributes("aria-checked"))).toEqual([
      "false",
      "false",
    ]);
    expect(button(wrapper, "Add to library").attributes("disabled")).toBeDefined();
  });

  it("is not shown for an option that wouldn't duplicate it, which adds without a choice", async () => {
    const { sent } = serve([json(withDuplicates()), json(running)]);
    const wrapper = await mountPage();
    await decide(wrapper, "Keep both");

    await choose(wrapper, 1);
    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();

    expect(sent).toEqual([{ action: "apply", album: 3, revision: 1, candidate: 1 }]);
  });

  it("must be decided about again after choosing another option", async () => {
    const wrapper = await show(withDuplicates());
    await decide(wrapper, "Keep both");

    await choose(wrapper, 2);

    expect(decisions(wrapper).map((each) => each.attributes("aria-checked"))).toEqual([
      "false",
      "false",
    ]);
    expect(button(wrapper, "Add to library").attributes("disabled")).toBeDefined();
  });

  it("must be decided about again when a search replaces the releases", async () => {
    // The same releases, as a search or rescan can give: the same keys.
    serve([json(withDuplicates()), json(withDuplicates(2))]);
    const wrapper = await mountPage();
    await decide(wrapper, "Keep both");

    await button(wrapper, "Rescan files").trigger("click");
    await flushPromises();

    expect(decisions(wrapper).map((each) => each.attributes("aria-checked"))).toEqual([
      "false",
      "false",
    ]);
    expect(button(wrapper, "Add to library").attributes("disabled")).toBeDefined();
  });

  it("is kept beside the album added once Keep both is chosen", async () => {
    const { sent } = serve([json(withDuplicates()), json(running)]);
    const wrapper = await mountPage();

    await decide(wrapper, "Keep both");
    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();

    expect(dialog()).toBeNull();
    expect(sent).toEqual([
      { action: "apply", album: 3, revision: 1, candidate: 0, duplicate_action: "keep_both" },
    ]);
  });

  it("is replaced only once replacing is confirmed, and cancelling sends nothing", async () => {
    const { sent } = serve([json(withDuplicates()), json(running)]);
    const wrapper = await mountPage();
    await choose(wrapper, 2);
    await decide(wrapper, "Replace it");

    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();

    expect(dialog()?.textContent).toContain("Replace Portishead – Dummy?");
    expect(dialog()?.textContent).toContain(
      "The album already in the library will be removed, and its files deleted from the music folder. They can't be brought back.",
    );
    await pressInDialog("Cancel");
    expect(dialog()).toBeNull();
    expect(sent).toEqual([]);

    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();
    await pressInDialog("Replace and add");

    expect(dialog()).toBeNull();
    expect(sent).toEqual([{ action: "as_is", album: 3, revision: 1, duplicate_action: "replace" }]);
  });

  it("closes the confirmation, sending nothing, when the next album waits before it is answered", async () => {
    // Another tab answers while this one is confirming: the status, loaded
    // again, shows the next album, which has no duplicates.
    const { sent } = serve([json(withDuplicates()), json(waiting({ album: 4, folders: [WHITE] }))]);
    const queryClient = createQueryClient();
    const wrapper = await mountPage(queryClient);
    await decide(wrapper, "Replace it");
    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();
    expect(dialog()).not.toBeNull();

    await queryClient.refetchQueries();
    await flushPromises();

    expect(wrapper.get("h2").text()).toBe(WHITE);
    expect(dialog()).toBeNull();
    expect(sent).toEqual([]);
  });

  it("is named in the result of an album that replaced it or was kept beside it", async () => {
    const replaced: AlbumName = { album_id: 5, album_artist: "Portishead", album: "Dummy" };
    const wrapper = await show({
      status: "finished",
      chosen: [FOLDER],
      albums: [
        { ...IMPORTED, duplicates: { action: "replace", albums: [replaced] } },
        { ...IMPORTED, folders: [DUMMY], duplicates: { action: "keep_both", albums: [replaced] } },
      ],
      left_out: [],
    });

    const text = wrapper.text();
    expect(text).toContain(
      `Imported${PASTEL}With the release's tags · 2 tracks · Replaced Portishead – Dummy`,
    );
    expect(text).toContain(
      `Imported${DUMMY}With the release's tags · 2 tracks · Kept beside Portishead – Dummy`,
    );
  });

  it("is named, with its files gone, in the cleanup of an album that was replacing it", async () => {
    const wrapper = await show({
      status: "interrupted",
      interrupted: {
        ...INTERRUPTED,
        replaced: [{ album_id: 5, album_artist: "Portishead", album: "Dummy" }],
      },
    });

    const text = wrapper.text();
    expect(text).toContain(
      "It was replacing these albums, which Beets had begun removing. Their files in the music folder are deleted, or partly deleted, and can't be brought back:",
    );
    expect(text).toContain("Portishead – Dummy");
  });
});

describe("looking a waiting album up again", () => {
  function field(wrapper: VueWrapper, label: string) {
    const [found] = wrapper
      .findAll("label")
      .filter((each) => each.find("span").text() === label)
      .map((each) => each.get("input"));
    if (found === undefined) {
      throw new Error(`No field ${label}`);
    }
    return found;
  }

  async function type(wrapper: VueWrapper, label: string, text: string): Promise<void> {
    await field(wrapper, label).setValue(text);
  }

  const FOUND: Candidate = { ...POOR_CANDIDATE, album: "Dummy (Deluxe)", origin: "search" };

  it.each([
    [
      "Search sends the artist and album",
      async (wrapper: VueWrapper) => {
        await type(wrapper, "Artist", " Portishead ");
        await type(wrapper, "Album", "Dummy");
        await button(wrapper, "Search").trigger("click");
      },
      { action: "search", album: 3, search_artist: "Portishead", search_album: "Dummy" },
    ],
    [
      "Enter in a search field searches",
      async (wrapper: VueWrapper) => {
        await type(wrapper, "Artist", "Portishead");
        await type(wrapper, "Album", "Dummy");
        await field(wrapper, "Album").trigger("keydown", { key: "Enter" });
      },
      { action: "search", album: 3, search_artist: "Portishead", search_album: "Dummy" },
    ],
    [
      "Look up sends the release link or ID",
      async (wrapper: VueWrapper) => {
        await type(wrapper, "MusicBrainz release link or ID", "https://musicbrainz.org/release/x ");
        await button(wrapper, "Look up").trigger("click");
      },
      { action: "release_id", album: 3, release_id: "https://musicbrainz.org/release/x" },
    ],
    [
      "Rescan files sends a rescan",
      async (wrapper: VueWrapper) => {
        await button(wrapper, "Rescan files").trigger("click");
      },
      { action: "rescan", album: 3 },
    ],
  ])("%s", async (_, act, expected) => {
    const { sent } = serve([json(waiting()), json(running)]);
    const wrapper = await mountPage();

    await act(wrapper);
    await flushPromises();

    expect(sent).toEqual([expected]);
  });

  it.each([
    ["no artist", "", "Dummy"],
    ["no album", "Portishead", ""],
    ["a blank artist", "  ", "Dummy"],
  ])("can't search with %s", async (_, artist, album) => {
    const { sent } = serve([json(waiting())]);
    const wrapper = await mountPage();
    await type(wrapper, "Artist", artist);
    await type(wrapper, "Album", album);

    await field(wrapper, "Album").trigger("keydown", { key: "Enter" });
    await flushPromises();

    expect(button(wrapper, "Search").attributes("disabled")).toBeDefined();
    expect(sent).toEqual([]);
  });

  it("can't look up a blank release link or ID", async () => {
    serve([json(waiting())]);
    const wrapper = await mountPage();

    await type(wrapper, "MusicBrainz release link or ID", "  ");

    expect(button(wrapper, "Look up").attributes("disabled")).toBeDefined();
  });

  it("shows the album with no answer allowed while it is looked up again", async () => {
    await show({ ...running, looking_up: QUESTION });
    const wrapper = await mountPage();

    expect(wrapper.get("h2").text()).toBe(DUMMY);
    expect(statuses(wrapper)).toContain("Looking the album up again…");
    for (const each of [...buttons(wrapper), ...options(wrapper), ...wrapper.findAll("input")]) {
      expect(each.attributes("disabled")).toBeDefined();
    }
  });

  it("keeps what was typed while the album is looked up, and after", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    serve([
      json(waiting()),
      json({ ...running, looking_up: QUESTION }),
      json(waiting({ kept: { answer: "search", reason: "nothing_found", lookup_error: null } })),
    ]);
    const wrapper = await mountUnsettled();
    await vi.advanceTimersByTimeAsync(0);
    await type(wrapper, "Artist", "Sigur Ros");
    await type(wrapper, "Album", "Agaetis byrjun");

    await button(wrapper, "Search").trigger("click");
    await vi.advanceTimersByTimeAsync(0);
    await nextTick();

    expect(statuses(wrapper)).toContain("Looking the album up again…");
    expect(field(wrapper, "Artist").element.value).toBe("Sigur Ros");

    await vi.advanceTimersByTimeAsync(RUNNING_POLL_INTERVAL);
    await nextTick();

    expect(statuses(wrapper)).not.toContain("Looking the album up again…");
    expect(wrapper.text()).toContain("Your search found no release");
    expect(field(wrapper, "Artist").element.value).toBe("Sigur Ros");
    expect(field(wrapper, "Album").element.value).toBe("Agaetis byrjun");
  });

  it("starts the next album with empty search fields", async () => {
    serve([json(waiting()), json(waiting({ album: 4, folders: [WHITE], left_out: [] }))]);
    const wrapper = await mountPage();
    await type(wrapper, "Artist", "Beatles");
    await type(wrapper, "MusicBrainz release link or ID", "something");

    await button(wrapper, "Skip this album").trigger("click");
    await flushPromises();

    expect(wrapper.get("h2").text()).toBe(WHITE);
    expect(field(wrapper, "Artist").element.value).toBe("");
    expect(field(wrapper, "MusicBrainz release link or ID").element.value).toBe("");
  });

  it("keeps the chosen release when a search leaves the list as it was", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    serve([
      json(waiting()),
      json({ ...running, looking_up: QUESTION }),
      json(waiting({ kept: { answer: "search", reason: "nothing_found", lookup_error: null } })),
    ]);
    const wrapper = await mountUnsettled();
    await vi.advanceTimersByTimeAsync(0);
    await options(wrapper)[1]?.trigger("click");
    await type(wrapper, "Artist", "Portishead");
    await type(wrapper, "Album", "Dummy");

    await button(wrapper, "Search").trigger("click");
    await vi.advanceTimersByTimeAsync(0);
    await vi.advanceTimersByTimeAsync(RUNNING_POLL_INTERVAL);
    await nextTick();

    expect(wrapper.text()).toContain("Your search found no release");
    expect(options(wrapper).map((option) => option.attributes("aria-checked"))).toEqual([
      "false",
      "true",
      "false",
    ]);
  });

  it("shows new results in place of the list, with how they were found, the best chosen", async () => {
    const { sent } = serve([json(waiting()), json(waiting({ revision: 2, candidates: [FOUND] }))]);
    const wrapper = await mountPage();
    await choose(wrapper, 1);
    await button(wrapper, "Rescan files").trigger("click");
    await flushPromises();

    expect(options(wrapper).map((option) => option.text())).toEqual([
      expect.stringContaining("Unknown artist – Dummy (Deluxe)"),
      expect.stringContaining("The files' own tags"),
    ]);
    expect(options(wrapper)[0]?.text()).toContain("Found by your search");
    expect(options(wrapper)[0]?.attributes("aria-checked")).toBe("true");

    await button(wrapper, "Add to library").trigger("click");
    await flushPromises();

    expect(sent).toEqual([
      { action: "rescan", album: 3 },
      { action: "apply", album: 3, revision: 2, candidate: 0 },
    ]);
  });

  it.each([
    [
      { answer: "search", reason: "nothing_found", lookup_error: null },
      "Your search found no release, so the releases offered before are still shown.",
    ],
    [
      { answer: "release_id", reason: "lookup_failed", lookup_error: "ConnectionError" },
      "That release ID couldn't be looked up (ConnectionError), so the releases offered before are still shown. Try again later.",
    ],
    [
      {
        answer: "rescan",
        reason: "no_audio",
        left_out: [{ path: `${DUMMY}/cover.jpg`, reason: "not_audio" }],
      },
      "Rescanning found no file that can be imported in the album's folders, so the album is shown as it was.",
    ],
  ] satisfies [AlbumQuestion["kept"], string][])(
    "says why a lookup kept the releases shown: %o",
    async (kept, message) => {
      const wrapper = await show(waiting({ kept }));

      const [shown] = statuses(wrapper).filter((each) => each.startsWith(message));
      expect(shown).toBeDefined();
      if (kept.answer === "rescan") {
        expect(shown).toContain(`1 file found${DUMMY}/cover.jpg: not audio`);
      }
      expect(options(wrapper)).toHaveLength(3);
    },
  );

  it.each([
    [
      "invalid_release_id",
      "That isn't a MusicBrainz release ID or link. Copy the link of the release's page on musicbrainz.org, or the ID at its end.",
    ],
    [
      "revision_not_current",
      "The releases offered for the album have changed, so nothing was added. They are shown as they are now: choose again.",
    ],
  ])("shows why %s refused the answer", async (code, message) => {
    serve([json(waiting())], () => Promise.resolve(json({ error: code, message: "No." }, 400)()));
    const wrapper = await mountPage();
    await type(wrapper, "MusicBrainz release link or ID", "nonsense");

    await button(wrapper, "Look up").trigger("click");
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toBe(message);
  });
});

describe("editing the files' own tags", () => {
  const OWN = 2;
  const TITLE = `Title of ${MYSTERONS}`;

  function field(wrapper: VueWrapper, label: string) {
    const [found] = wrapper
      .findAll("label")
      .filter((each) => each.find("span").text() === label)
      .map((each) => each.get("input"));
    return found ?? wrapper.get(`input[aria-label="${label}"]`);
  }

  async function edit(wrapper: VueWrapper): Promise<void> {
    await choose(wrapper, OWN);
    await button(wrapper, "Edit tags").trigger("click");
  }

  const EDITED: MatchDetail = {
    ...OWN_TAGS,
    album_tags: [
      { tag: "albumartist", ...kept("Portishead") },
      { tag: "album", ...changed("Dummy", "Dummy (Live)") },
      { tag: "label", ...kept(null) },
    ],
  };

  it("offers Edit tags only for the files' own tags", async () => {
    const wrapper = await show(waiting());
    expect(buttons(wrapper).map((each) => each.text())).not.toContain("Edit tags");

    await choose(wrapper, OWN);

    expect(buttons(wrapper).map((each) => each.text())).toContain("Edit tags");
  });

  it("fills the editor with the values the album would be added with", async () => {
    const wrapper = await show(waiting());

    await edit(wrapper);

    expect(field(wrapper, "Album artist").element.value).toBe("Portishead");
    expect(field(wrapper, "Album title").element.value).toBe("Dummy");
    expect(field(wrapper, "Year").element.value).toBe("");
    expect(field(wrapper, `Disc of ${MYSTERONS}`).element.value).toBe("");
    expect(field(wrapper, `Track of ${MYSTERONS}`).element.value).toBe("1");
    expect(field(wrapper, TITLE).element.value).toBe("Mysterons");
    expect(field(wrapper, `Artist of ${MYSTERONS}`).element.value).toBe("Portishead");
    expect(button(wrapper, "Add to library").attributes("disabled")).toBeDefined();
    expect(statuses(wrapper)).toContain("Save or cancel your edits to add the album.");
  });

  it("sends only the values changed, and shows the edits once the album waits again", async () => {
    const { sent } = serve([
      json(waiting()),
      json(waiting({ revision: 2, own_tags: EDITED, own_tags_edited: true })),
    ]);
    const wrapper = await mountPage();
    await edit(wrapper);
    await field(wrapper, "Album title").setValue("Dummy (Live) ");
    await field(wrapper, `Track of ${MYSTERONS}`).setValue("4");
    await field(wrapper, "Year").setValue("1995");
    await field(wrapper, `Disc of ${MYSTERONS}`).setValue(" ");

    await button(wrapper, "Save edits").trigger("click");
    await flushPromises();

    expect(sent).toEqual([
      {
        action: "edit_own_tags",
        album: 3,
        revision: 1,
        album_tags: { album: "Dummy (Live)", year: 1995 },
        tracks: { [MYSTERONS]: { track: 4 } },
      },
    ]);
    expect(wrapper.find(`input[aria-label="${TITLE}"]`).exists()).toBe(false);
    expect(wrapper.text()).toContain(
      "Adding the album with its files' own tags, as you edited them, would store:",
    );
    expect(options(wrapper)[OWN]?.attributes("aria-checked")).toBe("true");
  });

  it.each([
    [true, "Adding the album with its files' own tags, as you edited them, would store:"],
    [false, "Adding the album with its files' own tags changes nothing:"],
  ])(
    "says whether edits change anything as the API says (edited: %s), not as the changes shown",
    async (edited, heading) => {
      const wrapper = await show(waiting({ own_tags_edited: edited }));

      await choose(wrapper, OWN);

      expect(wrapper.text()).toContain(heading);
    },
  );

  it.each([
    ["Cancel", (wrapper: VueWrapper) => field(wrapper, TITLE).setValue("Something else")],
    ["Save edits", () => Promise.resolve()],
  ])("sends nothing for %s with nothing to save, and closes the editor", async (name, change) => {
    const { sent } = serve([json(waiting())]);
    const wrapper = await mountPage();
    await edit(wrapper);
    await change(wrapper);

    await button(wrapper, name).trigger("click");
    await flushPromises();

    expect(sent).toEqual([]);
    expect(buttons(wrapper).map((each) => each.text())).toContain("Edit tags");
    expect(wrapper.find(`input[aria-label="${TITLE}"]`).exists()).toBe(false);
  });

  it.each([
    ["a trailing space", "Mysterons "],
    ["only spaces", "   "],
  ])("leaves alone a title with %s unless it is edited", async (_, title) => {
    const spaced: MatchDetail = {
      ...OWN_TAGS,
      files: OWN_TAGS.files.map((file) => ({ ...file, title: kept(title) })),
    };
    const { sent } = serve([json(waiting({ own_tags: spaced }))]);
    const wrapper = await mountPage();
    await edit(wrapper);
    expect(field(wrapper, TITLE).element.value).toBe(title);

    await field(wrapper, "Year").setValue("1994");
    await button(wrapper, "Save edits").trigger("click");
    await flushPromises();

    expect(sent).toEqual([
      { action: "edit_own_tags", album: 3, revision: 1, album_tags: { year: 1994 } },
    ]);
  });

  it("won't save a number that isn't a whole number, and says why", async () => {
    const { sent } = serve([json(waiting())]);
    const wrapper = await mountPage();
    await edit(wrapper);

    await field(wrapper, `Track of ${MYSTERONS}`).setValue("1a");
    await button(wrapper, "Save edits").trigger("click");

    expect(sent).toEqual([]);
    expect(statuses(wrapper)).toContain(
      `The track number of ${MYSTERONS} must be a whole number, or empty.`,
    );
    expect(button(wrapper, "Save edits").attributes("disabled")).toBeDefined();
  });

  it("shows a refusal of the edits in the editor, which stays open", async () => {
    serve([json(waiting())], () =>
      Promise.resolve(
        json(
          {
            error: "blank_tag",
            message: `The title of the track of '${MYSTERONS}' can't be blank.`,
          },
          400,
        )(),
      ),
    );
    const wrapper = await mountPage();
    await edit(wrapper);
    await field(wrapper, TITLE).setValue("");

    await button(wrapper, "Save edits").trigger("click");
    await flushPromises();

    expect(wrapper.findAll("[role=alert]").map((each) => each.text())).toEqual([
      `That tag can't be left empty, so nothing was changed. Details: The title of the track of '${MYSTERONS}' can't be blank.`,
    ]);
    expect(field(wrapper, TITLE).element.value).toBe("");
  });

  it("chooses the best release again after a refused edit and a search", async () => {
    // The first answer, the edit, is refused; the second, a search, finds
    // the releases of revision 2.
    let answers = 0;
    serve([() => (answers === 2 ? json(waiting({ revision: 2 })) : json(waiting()))()], () => {
      answers += 1;
      const refused = json({ error: "blank_tag", message: "The title can't be blank." }, 400);
      return Promise.resolve((answers === 1 ? refused : json(running, 202))());
    });
    const wrapper = await mountPage();
    await edit(wrapper);
    await field(wrapper, TITLE).setValue("");
    await button(wrapper, "Save edits").trigger("click");
    await flushPromises();
    await button(wrapper, "Cancel").trigger("click");
    await choose(wrapper, 1);

    await field(wrapper, "Artist").setValue("Portishead");
    await field(wrapper, "Album").setValue("Dummy");
    await button(wrapper, "Search").trigger("click");
    await flushPromises();

    expect(options(wrapper)[0]?.attributes("aria-checked")).toBe("true");
    expect(options(wrapper)[1]?.attributes("aria-checked")).toBe("false");
  });

  it("allows no answer while the edits are sent, or applied", async () => {
    serve([json(waiting()), json({ ...running, editing: QUESTION })], () => new Promise(() => {}));
    const wrapper = await mountPage();
    await edit(wrapper);
    await field(wrapper, TITLE).setValue("Mysterons (Live)");

    await button(wrapper, "Save edits").trigger("click");
    await flushPromises();

    expect(statuses(wrapper)).toContain("Sending the answer…");
    for (const each of [...buttons(wrapper), ...options(wrapper), ...wrapper.findAll("input")]) {
      expect(each.attributes("disabled")).toBeDefined();
    }
  });

  it("shows the album with no answer allowed while its edits are applied", async () => {
    const wrapper = await show({ ...running, editing: QUESTION });

    expect(wrapper.text()).toContain(
      `Importing ${FOLDER}: your edits to this album are being applied.`,
    );
    expect(statuses(wrapper)).toContain("Applying your edits…");
    for (const each of [...buttons(wrapper), ...options(wrapper), ...wrapper.findAll("input")]) {
      expect(each.attributes("disabled")).toBeDefined();
    }
  });
});
