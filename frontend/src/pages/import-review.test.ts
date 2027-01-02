import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

import type { AlbumReview, EditableTag, ImportStatus, ReviewedTrack } from "../queries/imports";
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

const TEXT = { kind: "text", required: false, minimum: null, maximum: null } as const;
const YEAR = { kind: "whole_number", required: false, minimum: 1, maximum: 9999 } as const;
const GAIN = { kind: "decimal", required: false, minimum: -128, maximum: 127 } as const;

const EDITABLE: EditableTag[] = [
  { ...TEXT, tag: "album", level: "album", required: true },
  { ...TEXT, tag: "comp", level: "album", kind: "yes_no" },
  { ...TEXT, tag: "genres", level: "album", kind: "list" },
  { ...TEXT, tag: "label", level: "album" },
  { ...GAIN, tag: "rg_track_gain", level: "track" },
  { ...TEXT, tag: "title", level: "track", required: true },
  { ...YEAR, tag: "year", level: "album" },
];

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
    { tag: "comp", before: true, now: null, change: "removed" },
    { tag: "genres", before: null, now: ["Jazz", "Blues"], change: "added" },
    { tag: "year", before: 1964, now: 1965, change: "changed" },
  ],
  editable: EDITABLE,
  save_error: null,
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
  saving: null,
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

async function mountPage(queryClient = createQueryClient()): Promise<VueWrapper> {
  const wrapper = mountWithQueries(ImportPage, {
    queryClient,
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
      ["Tagcomp", "Beforeyes", "Now—none", "Changeremoved"],
      ["Taggenres", "Before—none", "NowJazz; Blues", "Changeadded"],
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
      "Its original in the inbox couldn't be read (ReadError), so no change to its tags can be shown, and they can't be edited here.",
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
      "Edit the tags of the album",
      "Edit the tags of 01 Be My Husband.flac",
      "Edit the tags of 02 Nobody Knows You.mp3",
      "Remove from library",
      "Keep",
    ]);
    expect(wrapper.text()).toContain("Finished so far");
    expect(wrapper.text()).not.toContain("To import more");
  });
});

describe("editing an album's tags in its review", () => {
  function field(wrapper: VueWrapper, name: string) {
    return wrapper.get<HTMLInputElement>(`input[aria-label="${name}"]`);
  }

  const EDIT_ALBUM = "Edit the tags of the album";
  const EDIT_TRACK = "Edit the tags of 01 Be My Husband.flac";

  async function editing(...buttons: string[]): Promise<{ wrapper: VueWrapper; sent: unknown[] }> {
    const sent = serve(reviewing());
    const wrapper = await mountPage();
    for (const name of buttons) {
      await button(wrapper, name).trigger("click");
    }
    return { wrapper, sent };
  }

  it("changes, clears and adds tags, counts the edits, and sends them with Save edits and keep", async () => {
    const { wrapper, sent } = await editing(EDIT_ALBUM, EDIT_TRACK);
    expect(field(wrapper, "year of the album").element.value).toBe("1965");
    // A tag with no value has a field too.
    expect(field(wrapper, "label of the album").element.value).toBe("");

    await field(wrapper, "year of the album").setValue("1966");
    expect(wrapper.text()).toContain("1 unsaved edit");
    await field(wrapper, "genres of the album").setValue("");
    await field(wrapper, "label of the album").setValue(" Philips ");
    await field(wrapper, "comp of the album").setValue("Yes");
    await field(wrapper, "title of 01 Be My Husband.flac").setValue("My Husband");
    await field(wrapper, "rg_track_gain of 01 Be My Husband.flac").setValue("-7.5");

    expect(wrapper.text()).toContain("6 unsaved edits");
    expect(wrapper.findAll("button").some((each) => each.text() === "Keep")).toBe(false);
    await button(wrapper, "Save edits and keep").trigger("click");
    await flushPromises();

    expect(sent).toEqual([
      {
        action: "keep",
        album: 4,
        album_tags: { comp: true, genres: null, label: "Philips", year: 1966 },
        tracks: { [COPY_1]: { rg_track_gain: -7.5, title: "My Husband" } },
      },
    ]);
  });

  it("keeps showing edits once editing is done, and counts none typed back to the tag's value", async () => {
    const { wrapper, sent } = await editing(EDIT_ALBUM);
    await field(wrapper, "label of the album").setValue("Philips");
    await field(wrapper, "year of the album").setValue("1966");
    await field(wrapper, "year of the album").setValue("1965");

    await button(wrapper, "Done editing the album").trigger("click");

    expect(wrapper.find("input").exists()).toBe(false);
    expect(wrapper.text()).toContain("1 unsaved edit");
    expect(rows(wrapper, "The album's tags")).toContainEqual([
      "Taglabel",
      "Before—none",
      "NowPhilips",
      "Changeedited, not saved",
    ]);
    expect(rows(wrapper, "The album's tags")).toContainEqual([
      "Tagyear",
      "Before1964",
      "Now1965",
      "Changechanged",
    ]);
    expect(sent).toEqual([]);
  });

  it("discards the edits, and Keep then sends none", async () => {
    const { wrapper, sent } = await editing(EDIT_ALBUM);
    await field(wrapper, "year of the album").setValue("1966");

    await button(wrapper, "Discard edits").trigger("click");

    expect(field(wrapper, "year of the album").element.value).toBe("1965");
    expect(wrapper.text()).not.toContain("unsaved");
    await button(wrapper, "Keep").trigger("click");
    await flushPromises();
    expect(sent).toEqual([{ action: "keep", album: 4 }]);
  });

  it.each([
    ["year of the album", "196x", "year must be a whole number from 1 to 9999, or empty."],
    ["year of the album", "0", "year must be a whole number from 1 to 9999, or empty."],
    ["comp of the album", "maybe", "comp must be yes or no, or empty."],
    ["album of the album", " ", "album can't be empty."],
    [
      "rg_track_gain of 01 Be My Husband.flac",
      "loud",
      "rg_track_gain must be a number from -128 to 127, or empty.",
    ],
  ])(
    "says what is wrong with %s as %j, and can't be saved until it is right",
    async (name, text, problem) => {
      const { wrapper } = await editing(EDIT_ALBUM, EDIT_TRACK);

      await field(wrapper, name).setValue(text);

      expect(wrapper.text()).toContain(problem);
      expect(button(wrapper, "Save edits and keep").attributes("disabled")).toBeDefined();
      await button(wrapper, "Discard edits").trigger("click");
      expect(button(wrapper, "Keep").attributes("disabled")).toBeUndefined();
    },
  );

  it("shows a tag the tracks disagree on with each value, and sets or clears it for the whole album", async () => {
    const label = (now: string | null) =>
      ({ tag: "label", before: now, now, change: "unchanged" }) as const;
    const sent = serve(
      reviewing({
        tracks: [
          { ...TRACK_1, tags: [...TRACK_1.tags, label("Philips")] },
          { ...TRACK_2, tags: [...TRACK_2.tags] },
        ],
      }),
    );
    const wrapper = await mountPage();
    await button(wrapper, EDIT_ALBUM).trigger("click");

    expect(field(wrapper, "label of the album").element.value).toBe("Philips / none");
    expect(wrapper.text()).toContain("differs between tracks");
    await field(wrapper, "label of the album").setValue("");
    await button(wrapper, "Save edits and keep").trigger("click");
    await flushPromises();

    expect(sent).toEqual([{ action: "keep", album: 4, album_tags: { label: null } }]);
  });

  it("offers no editing while a copy can't be read", async () => {
    serve(reviewing({ tracks: [TRACK_1, { ...TRACK_2, copy_error: "ReadError", tags: [] }] }));

    const wrapper = await mountPage();

    expect(wrapper.text()).toContain(
      "The album's tags can't be edited, because not all its files in the music folder can be read.",
    );
    expect(wrapper.findAll("button").map((each) => each.text())).toEqual([
      "Show unchanged tags",
      "Remove from library",
      "Keep",
    ]);
  });

  /** Serves each of `statuses` in turn, the next one once it is asked for again. */
  async function following(
    ...statuses: ImportStatus[]
  ): Promise<{ wrapper: VueWrapper; next: () => Promise<void> }> {
    const queryClient = createQueryClient();
    let at = 0;
    respondTo((request) => {
      if (request.method === "POST") {
        at += 1;
        return Promise.resolve(json({ ...running, saving: REVIEW }, 202)());
      }
      return Promise.resolve(json(statuses[at])());
    });
    const wrapper = await mountPage(queryClient);
    await button(wrapper, EDIT_ALBUM).trigger("click");
    await field(wrapper, "year of the album").setValue("1966");
    await button(wrapper, "Save edits and keep").trigger("click");
    await flushPromises();
    return {
      wrapper,
      next: async () => {
        at += 1;
        await queryClient.refetchQueries();
        await flushPromises();
      },
    };
  }

  const saving: ImportStatus = { ...running, saving: REVIEW };

  it("shows the edits while they are saved, and keeps them when saving fails", async () => {
    const { wrapper, next } = await following(
      reviewing(),
      saving,
      reviewing({ save_error: "The tags of 01.flac could not be written. Nothing was changed." }),
    );
    expect(wrapper.text()).toContain("Saving your edits…");
    expect(field(wrapper, "year of the album").element.value).toBe("1966");
    expect(field(wrapper, "year of the album").element.disabled).toBe(true);
    expect(button(wrapper, "Save edits and keep").attributes("disabled")).toBeDefined();

    await next();

    expect(wrapper.get("[role=alert]").text()).toBe(
      "Your edits couldn't be saved. The tags of 01.flac could not be written. Nothing was changed.",
    );
    expect(field(wrapper, "year of the album").element.value).toBe("1966");
    expect(wrapper.text()).toContain("1 unsaved edit");
    expect(button(wrapper, "Save edits and keep").attributes("disabled")).toBeUndefined();
  });

  it("drops the edits when another album's review arrives", async () => {
    const { wrapper, next } = await following(reviewing(), saving, reviewing({ album: 5 }));

    await next();

    expect(wrapper.find("input").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("unsaved");
    expect(button(wrapper, "Keep").attributes("disabled")).toBeUndefined();
  });

  it("says an edited album was", async () => {
    respondTo(() =>
      Promise.resolve(
        json({
          status: "finished",
          chosen: [FOLDER],
          left_out: [],
          albums: [
            {
              result: "imported",
              folders: [PASTEL],
              tags: "candidate",
              edited: true,
              album_id: 9,
              track_count: 2,
              left_out: [],
              duplicates: null,
            },
          ],
        } satisfies ImportStatus)(),
      ),
    );

    const wrapper = await mountPage();

    expect(wrapper.text()).toContain("With the release's tags · Edited in its review · 2 tracks");
  });
});
