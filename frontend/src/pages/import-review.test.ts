import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

import type { AlbumReview, ImportStatus, ReviewedTrack } from "../queries/imports";
import { createQueryClient } from "../queries/client";
import { json, mountWithQueries, respondTo, routerAt } from "../testing";
import ImportPage from "./import.vue";

// The import page while an album waits in its review. The rest of the page is
// tested in import.test.ts.

enableAutoUnmount(afterEach);

const FOLDER = "Downloads";
const PASTEL = `${FOLDER}/Nina Simone - Pastel Blues`;
const COPY_1 = "Nina Simone/Pastel Blues/01 Be My Husband.flac";
const COPY_2 = "Nina Simone/Pastel Blues/02 Nobody Knows You.mp3";

const TRACK_1: ReviewedTrack = {
  original: `${PASTEL}/01 Be My Husband.flac`,
  path: COPY_1,
  original_error: null,
  copy_error: null,
  tags: [{ tag: "title", before: "Be My Husband", now: "Be My Husband", change: "unchanged" }],
};

const TRACK_2: ReviewedTrack = {
  original: `${PASTEL}/02 Nobody Knows You.mp3`,
  path: COPY_2,
  original_error: null,
  copy_error: null,
  tags: [{ tag: "title", before: null, now: "Nobody Knows You", change: "added" }],
};

const REVIEW: AlbumReview = {
  album: 4,
  album_id: 9,
  album_artist: "Nina Simone",
  album_title: "Pastel Blues",
  release_id: "f5093c06-23e3-404f-aeaa-40f72885ee3a",
  track_count: 2,
  folders: [PASTEL],
  path: "Nina Simone/Pastel Blues",
  duplicates: null,
  tags: [
    { tag: "album", before: "Pastel Blues", now: "Pastel Blues", change: "unchanged" },
    { tag: "genres", before: null, now: ["Jazz", "Blues"], change: "added" },
    { tag: "comp", before: true, now: null, change: "removed" },
    { tag: "year", before: 1964, now: 1965, change: "changed" },
  ],
  tracks: [TRACK_1, TRACK_2],
};

function reviewing(review: Partial<AlbumReview> = {}): ImportStatus {
  return {
    status: "reviewing",
    chosen: [FOLDER],
    albums: [],
    left_out: [],
    review: { ...REVIEW, ...review },
  };
}

const running: ImportStatus = {
  status: "running",
  chosen: [FOLDER],
  albums: [],
  left_out: [],
  looking_up: null,
  editing: null,
};

/** Serves `status`, then `running` once an answer is sent. Returns the answers sent. */
function serve(status: ImportStatus): unknown[] {
  const sent: unknown[] = [];
  respondTo(async (request) => {
    const { pathname } = new URL(request.url);
    if (request.method === "GET" && pathname === "/api/import") {
      return json(sent.length === 0 ? status : running)();
    }
    if (request.method === "POST" && pathname === "/api/import/answer") {
      sent.push(await request.json());
      return json(running, 202)();
    }
    throw new Error(`Unexpected request: ${request.method} ${pathname}`);
  });
  return sent;
}

async function mountPage(): Promise<VueWrapper> {
  const wrapper = mountWithQueries(ImportPage, {
    queryClient: createQueryClient(),
    router: await routerAt("/import"),
  });
  await flushPromises();
  return wrapper;
}

function button(wrapper: VueWrapper, name: string) {
  const [first] = wrapper.findAll("button").filter((each) => each.text() === name);
  if (first === undefined) {
    throw new Error(`No button ${name}`);
  }
  return first;
}

/** Each row of the table named `label`, as its cells' text. */
function rows(wrapper: VueWrapper, label: string): string[][] {
  return wrapper
    .get(`[role=table][aria-label="${label}"]`)
    .findAll("[role=row]")
    .slice(1)
    .map((row) => row.findAll("[role=cell]").map((cell) => cell.text()));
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

describe("an album in its review", () => {
  it("says it is in the library, where, and shows its tags before and now with changes marked", async () => {
    serve(reviewing());

    const wrapper = await mountPage();

    expect(wrapper.get("h2").text()).toBe("Nina Simone – Pastel Blues");
    expect(wrapper.text()).toContain(
      `Release f5093c06-23e3-404f-aeaa-40f72885ee3a · 2 tracks · From ${PASTEL}`,
    );
    expect(wrapper.text()).toContain(
      "This album is now in your library, in Nina Simone/Pastel Blues in the music folder.",
    );
    // Nothing about choosing a release: the album is past that.
    expect(wrapper.text()).not.toContain("Nothing has been written yet");
    expect(wrapper.find("[role=radio]").exists()).toBe(false);
    expect(rows(wrapper, "The album's tags")).toEqual([
      ["Taggenres", "Before—none", "NowJazz; Blues", "Changeadded"],
      ["Tagcomp", "Beforeyes", "Now—none", "Changeremoved"],
      ["Tagyear", "Before1964", "Now1965", "Changechanged"],
    ]);
    expect(wrapper.findAll("h3").map((heading) => heading.text())).toEqual([
      "The album's tags",
      COPY_1,
      COPY_2,
    ]);
    expect(wrapper.text()).toContain(`From ${PASTEL}/01 Be My Husband.flac in the inbox`);
    expect(wrapper.text()).not.toContain("couldn't be read");
  });

  it("shows no change for a track it couldn't read, and says the album's tags leave it out", async () => {
    serve(
      reviewing({
        tracks: [
          { ...TRACK_1, copy_error: "ReadError", tags: [] },
          { ...TRACK_2, original_error: "ReadError", tags: [] },
          { ...TRACK_2, path: "Nina Simone/Pastel Blues/03 Read.mp3" },
        ],
      }),
    );

    const wrapper = await mountPage();

    expect(wrapper.text()).toContain(
      "Its copy in the music folder couldn't be read (ReadError), so no change to its tags can be shown.",
    );
    expect(wrapper.text()).toContain(
      "Its original in the inbox couldn't be read (ReadError), so no change to its tags can be shown.",
    );
    expect(wrapper.text()).toContain(
      "2 tracks couldn't be read, so the album's tags are compared over the other tracks only.",
    );
    // Only the track read both ways has a table, and none says nothing changed.
    expect(wrapper.findAll("[role=table]").map((table) => table.attributes("aria-label"))).toEqual([
      "The album's tags",
      "Tags of Nina Simone/Pastel Blues/03 Read.mp3",
    ]);
    expect(wrapper.text()).not.toContain("No tag changed.");
  });

  it("says no change can be shown when no track could be read both ways", async () => {
    serve(
      reviewing({
        tags: [],
        tracks: [
          { ...TRACK_1, copy_error: "ReadError", tags: [] },
          { ...TRACK_2, copy_error: "ReadError", tags: [] },
        ],
      }),
    );

    const wrapper = await mountPage();

    expect(wrapper.text()).toContain(
      "No track's files could both be read, so no change to the album's tags can be shown.",
    );
    expect(wrapper.find("[role=table]").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("No tag changed.");
  });

  it("hides unchanged tags until asked for", async () => {
    serve(reviewing());
    const wrapper = await mountPage();
    expect(wrapper.find(`[role=table][aria-label="Tags of ${COPY_1}"]`).exists()).toBe(false);
    expect(wrapper.text()).toContain("No tag changed.");

    await button(wrapper, "Show unchanged tags").trigger("click");

    expect(rows(wrapper, "The album's tags")[0]).toEqual([
      "Tagalbum",
      "BeforePastel Blues",
      "NowPastel Blues",
      "Changeunchanged",
    ]);
    expect(rows(wrapper, `Tags of ${COPY_1}`)).toEqual([
      ["Tagtitle", "BeforeBe My Husband", "NowBe My Husband", "Changeunchanged"],
    ]);
    expect(wrapper.text()).not.toContain("No tag changed.");

    await button(wrapper, "Hide unchanged tags").trigger("click");

    expect(rows(wrapper, "The album's tags")).toHaveLength(3);
  });

  it("sends keep for Keep", async () => {
    const sent = serve(reviewing());
    const wrapper = await mountPage();

    await button(wrapper, "Keep").trigger("click");
    await flushPromises();

    expect(sent).toEqual([{ action: "keep", album: 4 }]);
  });

  it("removes the album only once removing is confirmed, and cancelling sends nothing", async () => {
    const sent = serve(reviewing());
    const wrapper = await mountPage();

    await button(wrapper, "Remove from library").trigger("click");
    await flushPromises();

    expect(dialog()?.textContent).toContain("Remove Nina Simone – Pastel Blues from the library?");
    expect(dialog()?.textContent).toContain(
      "Its copies in the music folder will be deleted. The originals stay in the inbox, so you can import it again.",
    );
    expect(dialog()?.textContent).not.toContain("replaced");
    await pressInDialog("Cancel");
    expect(dialog()).toBeNull();
    expect(sent).toEqual([]);

    await button(wrapper, "Remove from library").trigger("click");
    await flushPromises();
    await pressInDialog("Remove from library");

    expect(sent).toEqual([{ action: "remove", album: 4 }]);
  });

  it("says a Remove refused once beets-ui has restarted changed nothing", async () => {
    // beets-ui restarted during the review, which kept the album: no import
    // has run since, and nothing waits for the answer.
    let restarted = false;
    respondTo((request) => {
      if (request.method === "GET") {
        return Promise.resolve(json(restarted ? null : reviewing())());
      }
      restarted = true;
      return Promise.resolve(json({ error: "not_waiting", message: "Refused." }, 409)());
    });
    const wrapper = await mountPage();

    await button(wrapper, "Remove from library").trigger("click");
    await flushPromises();
    await pressInDialog("Remove from library");
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toBe(
      "Nothing waits for an answer any more: it may have been answered in another tab. The import is shown as it is now. This request changed nothing. Check the library to see whether the album is still there.",
    );
    expect(wrapper.text()).toContain("No import has run since beets-ui started.");
  });

  it("warns that an album it replaced is gone, and won't come back if it is removed", async () => {
    serve(
      reviewing({
        duplicates: {
          action: "replace",
          albums: [{ album_id: 2, album_artist: "Nina Simone", album: "Pastel Blues (1965)" }],
        },
      }),
    );
    const wrapper = await mountPage();

    expect(wrapper.text()).toContain(
      "It replaced Nina Simone – Pastel Blues (1965), whose files were deleted. Removing this album won't bring it back.",
    );
    await button(wrapper, "Remove from library").trigger("click");
    await flushPromises();

    expect(dialog()?.textContent).toContain(
      "It replaced Nina Simone – Pastel Blues (1965), which is already gone and won't come back.",
    );
  });

  it("says an album kept beside another was, without warning about removing it", async () => {
    serve(
      reviewing({
        duplicates: {
          action: "keep_both",
          albums: [{ album_id: 2, album_artist: "Nina Simone", album: "Pastel Blues" }],
        },
      }),
    );
    const wrapper = await mountPage();

    expect(wrapper.text()).toContain(
      "It was added beside Nina Simone – Pastel Blues, already in the library.",
    );
    await button(wrapper, "Remove from library").trigger("click");
    await flushPromises();

    expect(dialog()?.textContent).not.toContain("replaced");
  });

  it("offers no Stop or Skip: its ways out are Keep and Remove", async () => {
    serve(reviewing());

    const wrapper = await mountPage();

    expect(wrapper.findAll("button").map((each) => each.text())).toEqual([
      "Show unchanged tags",
      "Remove from library",
      "Keep",
    ]);
    expect(wrapper.text()).toContain("Finished so far");
    expect(wrapper.text()).not.toContain("To import more");
  });
});
