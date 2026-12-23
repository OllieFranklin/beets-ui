import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";

import type {
  AlbumQuestion,
  AlbumResult,
  ImportStatus,
  InterruptedAlbum,
} from "../queries/imports";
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
  album_id: 8,
  track_count: 2,
  left_out: [{ path: `${PASTEL}/cover.jpg`, reason: "not_audio" }],
};

const QUESTION: AlbumQuestion = {
  album: 3,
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
    },
    { artist: null, album: null, year: null, track_count: 3, match: 40, data_source: null },
  ],
  lookup_error: null,
};

const running: ImportStatus = { status: "running", folder: FOLDER, albums: [], left_out: [] };

function waiting(question: Partial<AlbumQuestion> = {}): ImportStatus {
  return {
    status: "waiting",
    folder: FOLDER,
    albums: [IMPORTED],
    left_out: [],
    question: { ...QUESTION, ...question },
  };
}

// One album of each result, and a file in no album.
const ENDED: Pick<ImportStatus & { status: "finished" }, "folder" | "albums" | "left_out"> = {
  folder: FOLDER,
  albums: [
    IMPORTED,
    { ...IMPORTED, folders: [DUMMY], tags: "own", track_count: 1, left_out: [] },
    { result: "skipped_duplicate", folders: [WHITE], left_out: [] },
    { result: "skipped", folders: [AGAETIS], left_out: [] },
    { result: "not_imported", folders: [`${FOLDER}/Unread`], left_out: [] },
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

async function mountPage(): Promise<VueWrapper> {
  const wrapper = mountWithQueries(ImportPage, { router: await routerAt("/import") });
  await flushPromises();
  return wrapper;
}

async function show(status: ImportStatus | null): Promise<VueWrapper> {
  serve([json(status)]);
  return mountPage();
}

function button(wrapper: VueWrapper, name: string) {
  const found = wrapper.findAll("button").filter((each) => each.text() === name);
  const [first] = found;
  if (first === undefined) {
    throw new Error(`No button ${name}`);
  }
  return first;
}

function buttons(wrapper: VueWrapper) {
  return wrapper.findAll("button");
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
    expect(wrapper.text()).toContain(`${PASTEL}Imported with the release's tags · 2 tracks`);
    expect(buttons(wrapper)).toHaveLength(0);
  });

  it("shows a waiting album's folders, its files left out, collapsed, and its releases best first", async () => {
    const wrapper = await show(waiting());

    expect(wrapper.get("h2").text()).toBe(DUMMY);
    const leftOut = wrapper.get("details");
    expect(leftOut.get("summary").text()).toBe("2 files left out");
    expect(leftOut.attributes("open")).toBeUndefined();
    expect(leftOut.text()).toContain(`${DUMMY}/03 Strangers.wav: MP3 audio in a WAV file`);
    expect(wrapper.findAll("h3").map((h3) => h3.text())).toEqual([
      "Portishead – Dummy",
      "Unknown artist – Unknown album",
    ]);
    expect(wrapper.text()).toContain("1994 · 11 tracks · 92.5% match · MusicBrainz");
    expect(wrapper.text()).toContain("No year · 3 tracks · 40.0% match · Unknown source");
    expect(buttons(wrapper).map((each) => each.text())).toEqual([
      "Add to library",
      "Add to library",
      "Use the files' own tags",
      "Skip this album",
      "Stop the import",
    ]);
    expect(wrapper.text()).toContain("Finished so far");
    expect(wrapper.text()).toContain(PASTEL);
  });

  it("says when no release was found for a waiting album", async () => {
    const wrapper = await show(waiting({ candidates: [] }));

    expect(wrapper.text()).toContain("No release was found for this album.");
    expect(wrapper.find("h3").exists()).toBe(false);
    expect(buttons(wrapper).map((each) => each.text())).toEqual([
      "Use the files' own tags",
      "Skip this album",
      "Stop the import",
    ]);
  });

  it("explains a failed lookup, and that the files' own tags can still be used", async () => {
    const wrapper = await show(waiting({ candidates: [], lookup_error: "ConnectionError" }));

    expect(wrapper.get("[role=status]").text()).toBe(
      "Looking the album up failed (ConnectionError), so no releases are offered. Its files' own tags can still be used, or skip it and import it again later.",
    );
    expect(wrapper.text()).not.toContain("No release was found");
  });

  it("shows every album's result and the files in no album once an import has finished", async () => {
    const wrapper = await show({ status: "finished", ...ENDED });

    expect(wrapper.get("[role=status]").text()).toBe(`The import of ${FOLDER} has finished.`);
    const text = wrapper.text();
    for (const expected of [
      `${PASTEL}Imported with the release's tags · 2 tracks1 file left out`,
      `${DUMMY}Imported with its files' own tags · 1 track`,
      `${WHITE}Skipped: the library already has an album by this artist with this title`,
      `${AGAETIS}Skipped`,
      `${FOLDER}/UnreadNot imported: the import was stopped`,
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
    expect(wrapper.text()).toContain(`${FOLDER}/UnreadNot imported`);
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
    expect(wrapper.text()).toContain(`${PASTEL}Imported with the release's tags`);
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

describe("answering the album an import waits on", () => {
  it.each([
    ["Use the files' own tags", { action: "as_is", album: 3 }],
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

  it("adds a release by its index in the question", async () => {
    const { sent } = serve([json(waiting()), json(running)]);
    const wrapper = await mountPage();

    const second = buttons(wrapper)[1];
    await second?.trigger("click");
    await flushPromises();

    expect(sent).toEqual([{ action: "apply", album: 3, candidate: 1 }]);
  });

  it("can't give another answer while one is being sent", async () => {
    const { sent } = serve([json(waiting())], () => new Promise<never>(() => undefined));
    const wrapper = await mountPage();

    await button(wrapper, "Skip this album").trigger("click");
    await button(wrapper, "Stop the import").trigger("click");
    await flushPromises();

    expect(sent).toEqual([{ action: "skip", album: 3 }]);
    for (const each of buttons(wrapper)) {
      expect(each.attributes("disabled")).toBeDefined();
    }
    expect(wrapper.get("[role=status]").text()).toBe("Sending the answer…");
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

      await button(wrapper, "Use the files' own tags").trigger("click");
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
