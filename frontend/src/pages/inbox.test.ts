import {
  enableAutoUnmount,
  flushPromises,
  type DOMWrapper,
  type VueWrapper,
} from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import type { Router } from "vue-router";

import type { Inbox, InboxFolder } from "../queries/inbox";
import type { ImportStatus } from "../queries/imports";
import {
  failToConnect,
  json,
  mountWithQueries,
  neverRespond,
  respondTo,
  routerAt,
} from "../testing";
import InboxPage from "./inbox.vue";

enableAutoUnmount(afterEach);

const PASTEL = "Nina Simone - Pastel Blues";
const WHITE = "The Beatles - The Beatles";

/** A folder that imports `albums`, or, with a reason, can't be imported. */
function folder(
  path: string,
  { album = null, albums = [], folders = [], reason = null }: FolderFields = {},
): InboxFolder {
  return {
    path,
    name: path.split("/").at(-1) ?? path,
    importable: reason === null,
    not_importable: reason,
    album,
    albums,
    folders,
  };
}

type FolderFields = {
  album?: number | null;
  albums?: number[];
  folders?: InboxFolder[];
  reason?: InboxFolder["not_importable"];
};

/** The inbox itself, holding `folders`, and maybe an album of loose tracks. */
function root(folders: InboxFolder[], album: number | null = null): InboxFolder {
  return { ...folder(".", { album, folders, reason: "whole_inbox" }), name: "Inbox" };
}

// The seeded inbox, shortened: an album with cover art, a multi-disc album
// whose discs are folders, and a folder of scans that is no album.
const seeded: Inbox = {
  albums: [
    {
      folders: [PASTEL],
      disc_folders: [],
      track_count: 2,
      formats: ["FLAC", "MP3"],
      disc_count: 1,
      left_out: [{ path: `${PASTEL}/cover.jpg`, reason: "not_audio" }],
    },
    {
      folders: [WHITE, `${WHITE}/CD1`, `${WHITE}/CD2`],
      disc_folders: [`${WHITE}/CD1`, `${WHITE}/CD2`],
      track_count: 3,
      formats: ["FLAC", "MP3"],
      disc_count: 2,
      left_out: [],
    },
  ],
  left_out: [{ path: "Scans/front.jpg", reason: "not_audio" }],
  folders: [
    root([
      folder(PASTEL, { album: 0, albums: [0] }),
      folder("Scans", { reason: "no_album" }),
      // The album's disc folders are not folders of their own.
      folder(WHITE, { album: 1, albums: [1] }),
    ]),
  ],
};

/** The seeded inbox, with one folder above both albums, which imports them. */
const withParent: Inbox = {
  ...seeded,
  folders: [
    root([
      folder("Downloads", {
        albums: [0, 1],
        folders: seeded.folders.flatMap((inbox) => inbox.folders),
      }),
    ]),
  ],
};

const SET = { track_count: 2, formats: ["MP3"], disc_count: 2, left_out: [] };

/** An album whose discs are folders side by side, in a folder or at the top. */
function siblingDiscs(parent: string): Inbox {
  const discs = ["Set Disc 1", "Set Disc 2"].map((disc) =>
    parent === "." ? disc : `${parent}/${disc}`,
  );
  const first = folder(discs[0] ?? "", {
    album: 0,
    reason: parent === "." ? "part_of_album_at_top" : "part_of_album",
  });
  return {
    // Beets adds folders below a disc to the album; the server says which are discs.
    albums: [{ ...SET, folders: [...discs, `${discs[0] ?? ""}/Scans`], disc_folders: discs }],
    left_out: [],
    folders: [root(parent === "." ? [first] : [folder(parent, { albums: [0], folders: [first] })])],
  };
}

type Requests = { body: unknown; path: string }[];

/**
 * Answers GET /api/inbox with `inbox`, POST /api/import with `started`, and
 * GET /api/import with `current`: no import, unless a test gives one.
 */
function serve(
  inbox: () => Response,
  started: () => Response = json({}),
  current: () => Response = json(null),
): Requests {
  const requests: Requests = [];
  respondTo(async (request) => {
    const { pathname } = new URL(request.url);
    if (request.method === "GET" && pathname === "/api/inbox") {
      return inbox();
    }
    if (request.method === "GET" && pathname === "/api/import") {
      return current();
    }
    if (request.method === "POST" && pathname === "/api/import") {
      requests.push({ path: pathname, body: await request.json() });
      return started();
    }
    throw new Error(`Unexpected request: ${request.method} ${pathname}`);
  });
  return requests;
}

/** The page at /inbox, once its requests have been answered. */
async function mountPage(router?: Router): Promise<VueWrapper> {
  const wrapper = mountWithQueries(InboxPage, { router: router ?? (await routerAt("/inbox")) });
  await flushPromises();
  return wrapper;
}

async function show(inbox: Inbox, started?: () => Response): Promise<VueWrapper> {
  serve(json(inbox), started);
  return mountPage();
}

function item(wrapper: VueWrapper, name: string): DOMWrapper<Element> {
  const found = wrapper
    .findAll("[role=treeitem]")
    .find((treeItem) => treeItem.find("p").text() === name);
  if (found === undefined) {
    throw new Error(`No tree item ${name}`);
  }
  return found;
}

async function choose(wrapper: VueWrapper, name: string): Promise<void> {
  await item(wrapper, name).trigger("click");
  await flushPromises();
}

function importButton(wrapper: VueWrapper) {
  return wrapper.get("button");
}

/** The text of the section that lists what would be imported. */
function toImport(wrapper: VueWrapper): string {
  const heading = wrapper.findAll("h2").find((h2) => h2.text() === "To import");
  const section = heading?.element.parentElement;
  if (section === undefined || section === null) {
    throw new Error("No To import section");
  }
  return section.textContent;
}

describe("the inbox page", () => {
  it("says it is loading until the server responds", async () => {
    neverRespond();

    const wrapper = mountWithQueries(InboxPage, { router: await routerAt("/inbox") });

    expect(wrapper.get("[role=status]").text()).toBe("Loading the inbox…");
  });

  it("says when the inbox is empty", async () => {
    const wrapper = await show({ albums: [], left_out: [], folders: [] });

    expect(wrapper.text()).toContain("The inbox is empty.");
    expect(wrapper.find("[role=tree]").exists()).toBe(false);
  });

  it("shows why the inbox couldn't be listed", async () => {
    serve(
      json(
        {
          error: "inbox_dir_not_found",
          message: "The inbox directory does not exist or is not an accessible directory.",
        },
        503,
      ),
    );

    const wrapper = await mountPage();

    expect(wrapper.get("[role=alert]").text()).toBe(
      "beets-ui can't open its inbox folder. Check that the folder holding the music to import is mounted as /inbox, and that beets-ui's user can read it.",
    );
    expect(wrapper.find("[role=tree]").exists()).toBe(false);
  });

  it("says when the server can't be reached", async () => {
    failToConnect();

    const wrapper = await mountPage();

    expect(wrapper.get("[role=alert]").text()).toContain("Couldn't reach the server.");
  });

  it("shows the folders as a tree, with each album's tracks, formats, discs and files left out", async () => {
    const wrapper = await show(seeded);

    expect(wrapper.get("[role=tree]").attributes("aria-label")).toBe("Inbox folders");
    expect(wrapper.findAll("[role=treeitem]").map((treeItem) => treeItem.text())).toEqual([
      "▾InboxImporting the whole inbox isn't possible yet: choose a folder in it",
      `${PASTEL}Album · 2 tracks · FLAC, MP3 · 1 disc · 1 file left out`,
      "ScansNo album here",
      `${WHITE}Album · 3 tracks · FLAC, MP3 · 2 discs (CD1, CD2)`,
    ]);
    expect(item(wrapper, WHITE).attributes("aria-level")).toBe("2");
  });

  it("shows an album whose discs are sibling folders as one row, chosen through the folder above", async () => {
    const wrapper = await show(siblingDiscs("Boxed"));

    expect(item(wrapper, "Set Disc 1, Set Disc 2").text()).toBe(
      "Set Disc 1, Set Disc 2Album · 2 tracks · MP3 · 2 discsIts discs are in separate folders: choose the folder above",
    );
    await choose(wrapper, "Set Disc 1, Set Disc 2");
    expect(toImport(wrapper)).toContain("Choose a folder above.");
    await choose(wrapper, "Boxed");
    expect(toImport(wrapper)).toContain("Boxed: 1 album, 2 tracks");
  });

  it("names the disc folders the server gives below the album's row", async () => {
    const wrapper = await show({
      ...seeded,
      albums: [
        {
          ...SET,
          folders: ["Album", "Album/CD1", "Album/CD1/Scans", "Album/CD2"],
          disc_folders: ["Album/CD1", "Album/CD2"],
        },
      ],
      folders: [root([folder("Album", { album: 0, albums: [0] })])],
    });

    expect(item(wrapper, "Album").text()).toContain("2 discs (CD1, CD2)");
  });

  it("says when a folder's name can't be imported", async () => {
    const wrapper = await show({
      ...seeded,
      folders: [root([folder("Caf\\xe9", { reason: "name_not_usable" })])],
    });

    expect(item(wrapper, "Caf\\xe9").text()).toContain(
      "beets-ui can't import a folder with this name, such as one that isn't valid text: rename it",
    );
  });

  it("says how to import sibling disc folders at the top of the inbox", async () => {
    const wrapper = await show(siblingDiscs("."));

    expect(item(wrapper, "Set Disc 1, Set Disc 2").text()).toContain(
      "Its discs are in separate folders: put them in a folder of their own to import them",
    );
  });

  it("shows an album of tracks loose in the inbox on the inbox's row, and says how to import it", async () => {
    const wrapper = await show({
      albums: [{ ...SET, folders: ["."], disc_folders: [] }],
      left_out: [],
      folders: [root([], 0)],
    });

    expect(item(wrapper, "Inbox").text()).toBe(
      "InboxAlbum · 2 tracks · MP3 · 2 discsImporting the whole inbox isn't possible yet: put these tracks in a folder of their own to import them",
    );
    await choose(wrapper, "Inbox");
    expect(item(wrapper, "Inbox").attributes("aria-selected")).toBe("false");
  });

  it("lists files in no album, collapsed", async () => {
    const wrapper = await show(seeded);

    const files = wrapper.get("details");
    expect(files.get("summary").text()).toBe("1 file in no album");
    expect(files.attributes("open")).toBeUndefined();
    expect(files.text()).toContain("Scans/front.jpg: not audio");
  });

  it("shows the albums a chosen folder would import, and its files left out, collapsed", async () => {
    const wrapper = await show(seeded);

    await choose(wrapper, PASTEL);

    expect(item(wrapper, PASTEL).attributes("aria-selected")).toBe("true");
    expect(toImport(wrapper)).toContain(`${PASTEL}: 1 album, 2 tracks, asked about in this order:`);
    const leftOut = wrapper
      .findAll("details")
      .find((details) => details.text().includes("left out"));
    expect(leftOut?.get("summary").text()).toBe("1 file left out");
    expect(leftOut?.attributes("open")).toBeUndefined();
    expect(leftOut?.text()).toContain(`${PASTEL}/cover.jpg: not audio`);
    expect(importButton(wrapper).attributes("disabled")).toBeUndefined();
  });

  it("lists a parent folder's albums in import order, with their total tracks", async () => {
    const wrapper = await show(withParent);

    await choose(wrapper, "Downloads");

    const text = toImport(wrapper);
    expect(text).toContain("Downloads: 2 albums, 5 tracks, asked about in this order:");
    expect(text.indexOf(PASTEL)).toBeLessThan(text.indexOf(WHITE));
  });

  it("chooses a folder with the keyboard", async () => {
    const wrapper = await show(seeded);

    await item(wrapper, WHITE).trigger("keydown", { key: "Enter" });
    await flushPromises();

    expect(item(wrapper, WHITE).attributes("aria-selected")).toBe("true");
    expect(toImport(wrapper)).toContain(`${WHITE}: 1 album, 3 tracks`);
  });

  it("doesn't choose a folder that can't be imported", async () => {
    const wrapper = await show(seeded);

    await choose(wrapper, "Scans");

    expect(item(wrapper, "Scans").attributes("aria-selected")).toBe("false");
    expect(toImport(wrapper)).toContain("Choose a folder above.");
    expect(importButton(wrapper).attributes("disabled")).toBeDefined();
  });

  it("keeps the folder chosen when one that can't be imported is clicked", async () => {
    const wrapper = await show(seeded);
    await choose(wrapper, PASTEL);

    await choose(wrapper, "Scans");

    expect(item(wrapper, PASTEL).attributes("aria-selected")).toBe("true");
    expect(toImport(wrapper)).toContain(`${PASTEL}: 1 album`);
  });

  it("starts importing the chosen folder, and goes to the import's page", async () => {
    const requests = serve(
      json(seeded),
      json(
        {
          status: "running",
          folder: WHITE,
          albums: [],
          left_out: [],
          looking_up: null,
          editing: null,
          saving: null,
        },
        202,
      ),
    );
    const router = await routerAt("/inbox");
    const wrapper = await mountPage(router);
    await choose(wrapper, WHITE);

    await importButton(wrapper).trigger("click");
    await flushPromises();

    expect(requests).toEqual([{ path: "/api/import", body: { folder: WHITE } }]);
    expect(router.currentRoute.value.path).toBe("/import");
  });

  it.each([
    [
      "running",
      {
        status: "running",
        folder: WHITE,
        albums: [],
        left_out: [],
        looking_up: null,
        editing: null,
        saving: null,
      },
      `The import of ${WHITE} is running.`,
    ],
    [
      "waiting",
      {
        status: "waiting",
        folder: WHITE,
        albums: [],
        left_out: [],
        question: {
          album: 1,
          revision: 1,
          folders: [WHITE],
          left_out: [],
          candidates: [],
          own_tags: { album_tags: [], files: [], tracks_without_file: [], files_without_track: [] },
          own_tags_edited: false,
          own_tags_duplicates: [],
          formats: [],
          lookup_error: null,
          kept: null,
        },
      },
      `The import of ${WHITE} is waiting for an answer about an album.`,
    ],
    [
      "reviewing",
      {
        status: "reviewing",
        folder: WHITE,
        albums: [],
        left_out: [],
        review: {
          album: 1,
          album_id: 1,
          album_artist: "The Beatles",
          album_title: "The Beatles",
          release_id: null,
          track_count: 0,
          folders: [WHITE],
          path: "The Beatles/The Beatles",
          duplicates: null,
          tags: [],
          editable: [],
          save_error: null,
          tracks: [],
        },
      },
      `The import of ${WHITE} is waiting for the review of an album it added.`,
    ],
  ] satisfies [string, ImportStatus, string][])(
    "says when an import is %s, with a link to it",
    async (_, current, message) => {
      serve(json(seeded), json({}), json(current));

      const wrapper = await mountPage();

      const notice = wrapper.get("[role=status]");
      expect(notice.text()).toBe(`${message} Go to the import`);
      expect(notice.get("a").attributes("href")).toBe("/import");
    },
  );

  it("says nothing about an import that has ended", async () => {
    serve(
      json(seeded),
      json({}),
      json({ status: "finished", folder: WHITE, albums: [], left_out: [] }),
    );

    const wrapper = await mountPage();

    expect(wrapper.find("[role=status]").exists()).toBe(false);
  });

  it("can't start a second import while the first is starting", async () => {
    let imports = 0;
    respondTo((request) => {
      const { pathname } = new URL(request.url);
      if (pathname === "/api/inbox") {
        return Promise.resolve(json(seeded)());
      }
      if (request.method === "GET" && pathname === "/api/import") {
        return Promise.resolve(json(null)());
      }
      imports += 1;
      return new Promise<never>(() => undefined);
    });
    const wrapper = await mountPage();
    await choose(wrapper, PASTEL);

    await importButton(wrapper).trigger("click");
    await importButton(wrapper).trigger("click");
    await flushPromises();

    expect(imports).toBe(1);
    expect(importButton(wrapper).text()).toBe("Starting the import…");
    expect(importButton(wrapper).attributes("disabled")).toBeDefined();
  });

  it("shows why an import was refused", async () => {
    const wrapper = await show(
      seeded,
      json({ error: "import_running", message: "An import is already running." }, 409),
    );
    await choose(wrapper, PASTEL);

    await importButton(wrapper).trigger("click");
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toBe(
      "Another import is running. Finish or stop it before starting a new one.",
    );
    expect(importButton(wrapper).attributes("disabled")).toBeUndefined();
  });
});
