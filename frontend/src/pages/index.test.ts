import { focusManager } from "@tanstack/vue-query";
import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createQueryClient } from "../queries/client";
import type { Track } from "../queries/tracks";
import {
  failToConnect,
  json,
  mountWithQueries,
  neverRespond,
  respondTo,
  respondWith,
} from "../testing";
import LibraryPage from "./index.vue";

enableAutoUnmount(afterEach);

// The table's virtualizer scrolls the window to where it already is when it
// starts. jsdom doesn't implement scrolling, and says so on the console.
beforeEach(() => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
});

function track(id: number, fields: Partial<Track> = {}): Track {
  return {
    id,
    title: `Title ${String(id)}`,
    artist: `Artist ${String(id)}`,
    album: `Album ${String(id)}`,
    length: 200,
    ...fields,
  };
}

/** An element's text as assistive technology reads it: without hidden parts. */
function spokenText(element: Element): string {
  const copy = element.cloneNode(true);
  if (!(copy instanceof Element)) {
    throw new Error("Expected an element");
  }
  for (const hidden of copy.querySelectorAll("[aria-hidden=true]")) {
    hidden.remove();
  }
  return copy.textContent.trim();
}

/** Each drawn data row's cells, as read aloud, in order. The header row is skipped. */
function rowTexts(wrapper: VueWrapper): string[][] {
  return wrapper
    .findAll("[role=row]")
    .filter((row) => row.find("[role=cell]").exists())
    .map((row) => row.findAll("[role=cell]").map((cell) => spokenText(cell.element)));
}

async function showLibrary(
  tracks: Track[],
  queryClient = createQueryClient(),
): Promise<VueWrapper> {
  respondWith(json(tracks));
  const wrapper = mountWithQueries(LibraryPage, { queryClient });
  await flushPromises();
  return wrapper;
}

async function showError(response: () => Response): Promise<string> {
  respondWith(response);
  const wrapper = mountWithQueries(LibraryPage);
  await flushPromises();
  expect(wrapper.find("[role=table]").exists()).toBe(false);
  return wrapper.get("[role=alert]").text();
}

describe("the library page", () => {
  it("says it is loading until the server responds", () => {
    neverRespond();

    const wrapper = mountWithQueries(LibraryPage);

    expect(wrapper.get("[role=status]").text()).toBe("Loading the library…");
  });

  it("says when the library is empty", async () => {
    const wrapper = await showLibrary([]);

    expect(wrapper.text()).toContain("The library is empty.");
    expect(wrapper.find("[role=table]").exists()).toBe(false);
  });

  it("lists each track's title, artist, album and length, in the API's order", async () => {
    const wrapper = await showLibrary([
      track(3, { title: "Jóga", artist: "Björk", album: "Homogenic", length: 305 }),
      track(1, { title: "Airbag", artist: "Radiohead", album: "OK Computer", length: 284 }),
      track(9, { title: "Long", artist: "Someone", album: "Live", length: 3725 }),
    ]);

    expect(rowTexts(wrapper)).toStrictEqual([
      ["Jóga", "Björk", "Homogenic", "5:05"],
      ["Airbag", "Radiohead", "OK Computer", "4:44"],
      ["Long", "Someone", "Live", "1:02:05"],
    ]);
  });

  it("is a table with column headers and its full row count", async () => {
    const wrapper = await showLibrary([track(1), track(2)]);

    const table = wrapper.get("[role=table]");
    expect(table.attributes("aria-label")).toBe("Tracks");
    expect(table.attributes("aria-rowcount")).toBe("3");
    expect(wrapper.findAll("[role=columnheader]").map((header) => header.text())).toStrictEqual([
      "Title",
      "Artist",
      "Album",
      "Length",
    ]);
    const rowIndexes = wrapper.findAll("[role=row]").map((row) => row.attributes("aria-rowindex"));
    expect(rowIndexes).toStrictEqual(["1", "2", "3"]);
  });

  it.each([
    ["title", { title: null }],
    ["artist", { artist: null }],
    ["album", { album: null }],
  ])("shows a track with no %s as a dash, read as none", async (_field, missing) => {
    const wrapper = await showLibrary([track(1, missing)]);

    const cells = wrapper.findAll("[role=cell]");
    const empty = cells.filter((cell) => spokenText(cell.element) === "none");
    expect(empty).toHaveLength(1);
    expect(empty[0]?.text()).toContain("—");
    expect(cells.filter((cell) => cell.text().includes("—"))).toHaveLength(1);
  });

  it.each([
    ["config_dir_not_configured", "beets-ui has no config folder set."],
    ["config_dir_not_found", "beets-ui can't open its config folder."],
    ["library_schema_mismatch", "isn't in the form this version of Beets expects"],
    ["library_newer_than_beets", "A newer version of Beets wrote the library"],
    ["library_migration_unsupported", "needs migrating in a way beets-ui can't do yet"],
    ["library_backup_failed", "couldn't back it up first"],
    ["library_migration_failed", "Migrating the library failed"],
    ["library_unreadable", "The library couldn't be read."],
  ])("explains %s", async (code, explanation) => {
    const message = await showError(json({ error: code, message: "From the server." }, 503));

    expect(message).toContain(explanation);
  });

  it.each([
    "library_schema_mismatch",
    "library_newer_than_beets",
    "library_migration_unsupported",
    "library_backup_failed",
    "library_migration_failed",
    "library_unreadable",
  ])("adds the server's details to %s", async (code) => {
    const message = await showError(
      json({ error: code, message: "items: missing column genres" }, 503),
    );

    expect(message).toContain("Details: items: missing column genres");
  });

  it("explains a track that isn't valid, with the server's details", async () => {
    const message = await showError(
      json(
        {
          error: "invalid_library_data",
          message: "Item 7: length is not a number",
          item_id: 7,
          field: "length",
        },
        500,
      ),
    );

    expect(message).toContain("A track in the library has a value beets-ui can't read");
    expect(message).toContain("Details: Item 7: length is not a number");
  });

  it.each([
    ["no body", () => new Response(null, { status: 502 })],
    ["an HTML body", () => new Response("<h1>Bad Gateway</h1>", { status: 502 })],
    ["an undocumented error code", json({ error: "something_new", message: "Hi" }, 503)],
  ])("explains a failure with %s", async (_case, response) => {
    const message = await showError(response);

    expect(message).toBe(
      "The server failed (HTTP 502) without saying why. The server's log has more.".replace(
        "502",
        String(response().status),
      ),
    );
  });

  it("keeps the loaded tracks when a refetch fails, with the failure above them", async () => {
    const queryClient = createQueryClient();
    const wrapper = await showLibrary([track(1, { title: "Airbag" })], queryClient);

    failToConnect();
    await queryClient.refetchQueries();
    await flushPromises();

    expect(rowTexts(wrapper)).toStrictEqual([["Airbag", "Artist 1", "Album 1", "3:20"]]);
    expect(wrapper.find("[role=alert]").exists()).toBe(false);
    expect(wrapper.get("[role=status]").text()).toBe(
      "Couldn't refresh the library, so the list below may be out of date. Couldn't reach the server. Check that beets-ui is running, then reload the page.",
    );
  });

  it("doesn't download the library again when the window regains focus", async () => {
    const requests = respondWith(json([track(1)]));
    mountWithQueries(LibraryPage);
    await flushPromises();

    focusManager.setFocused(false);
    focusManager.setFocused(true);
    await flushPromises();
    focusManager.setFocused(undefined);

    expect(requests).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["an HTML page", () => new Response("<h1>Please log in</h1>", { status: 200 })],
    [
      "an HTML page labelled as JSON",
      () =>
        new Response("<h1>Please log in</h1>", {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
    ],
    ["an empty body", () => new Response(null, { status: 200 })],
  ])(
    "explains a successful response with %s, which isn't a missing server",
    async (_case, response) => {
      const message = await showError(response);

      expect(message).toBe(
        "The server answered, but not with anything beets-ui can read. If beets-ui is behind a proxy or a login page, check that /api reaches beets-ui itself.",
      );
    },
  );

  it("explains a request that gets no response", async () => {
    failToConnect();

    const wrapper = mountWithQueries(LibraryPage);
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toBe(
      "Couldn't reach the server. Check that beets-ui is running, then reload the page.",
    );
  });
});

describe("a new install, with no library", () => {
  const noLibrary = json(
    { error: "library_not_found", message: "The config directory has no library database." },
    503,
  );

  /**
   * Answers GET /api/tracks with no library until POST /api/library has been
   * answered with `created`, and with an empty library after a 201.
   */
  function newInstall(created: () => Promise<Response>) {
    let exists = false;
    return respondTo(async (request) => {
      const { pathname } = new URL(request.url);
      if (request.method === "POST" && pathname === "/api/library") {
        const response = await created();
        exists = response.status === 201;
        return response;
      }
      if (request.method === "GET" && pathname === "/api/tracks") {
        return exists ? json([])() : noLibrary();
      }
      throw new Error(`Unexpected request: ${request.method} ${pathname}`);
    });
  }

  async function showNewInstall(created: () => Promise<Response>): Promise<VueWrapper> {
    newInstall(created);
    return mount();
  }

  async function mount(): Promise<VueWrapper> {
    const wrapper = mountWithQueries(LibraryPage);
    await flushPromises();
    return wrapper;
  }

  function button(wrapper: VueWrapper) {
    return wrapper.get("button");
  }

  it("explains that no library was found, and offers to create one", async () => {
    const wrapper = await showNewInstall(() => new Promise<never>(() => undefined));

    const prompt = wrapper.get("[role=status]").text();
    expect(prompt).toContain("No library was found in the config folder.");
    expect(prompt).toContain("If this is a new install, create one.");
    expect(prompt).toContain("check that the folder holding your library.db is mounted as /config");
    expect(button(wrapper).text()).toBe("Create a library");
    expect(button(wrapper).attributes("disabled")).toBeUndefined();
    expect(wrapper.find("[role=alert]").exists()).toBe(false);
  });

  it.each([
    "config_dir_not_configured",
    "config_dir_not_found",
    "library_schema_mismatch",
    "library_newer_than_beets",
    "library_migration_unsupported",
    "library_backup_failed",
    "library_migration_failed",
    "library_unreadable",
  ])("offers no button for %s", async (code) => {
    respondWith(json({ error: code, message: "From the server." }, 503));

    const wrapper = mountWithQueries(LibraryPage);
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).not.toBe("");
    expect(wrapper.find("button").exists()).toBe(false);
  });

  it("can't be pressed again while the library is being created", async () => {
    const requests = newInstall(() => new Promise<never>(() => undefined));
    const wrapper = await mount();

    await button(wrapper).trigger("click");
    await button(wrapper).trigger("click");
    await flushPromises();

    expect(button(wrapper).attributes("disabled")).toBeDefined();
    expect(button(wrapper).text()).toBe("Creating the library…");
    const posts = requests.mock.calls.filter(([request]) => request.method === "POST");
    expect(posts).toHaveLength(1);
  });

  it("sends an empty request, then shows the empty library", async () => {
    const requests = newInstall(() => Promise.resolve(json({ beets_version: "2.15.0" }, 201)()));
    const wrapper = await mount();

    await button(wrapper).trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("The library is empty.");
    expect(wrapper.find("button").exists()).toBe(false);
    expect(wrapper.find("[role=alert]").exists()).toBe(false);
    const [post] = requests.mock.calls.filter(([request]) => request.method === "POST");
    expect(await post?.[0].json()).toStrictEqual({});
  });

  it.each([
    [
      "music_dir_not_empty",
      409,
      "The music folder already has files in it, so this doesn't look like a new install",
    ],
    ["library_exists", 409, "The config folder already has a library"],
    ["config_dir_not_writable", 503, "beets-ui can't write to its config folder"],
    ["music_dir_not_found", 503, "beets-ui can't open its music folder."],
    ["library_creation_failed", 500, "beets-ui couldn't create the library, and left nothing"],
  ])("shows a refusal or failure, %s, and can be pressed again", async (code, status, text) => {
    const wrapper = await showNewInstall(() =>
      Promise.resolve(json({ error: code, message: "From the server." }, status)()),
    );

    await button(wrapper).trigger("click");
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toContain(text);
    expect(wrapper.get("[role=status]").text()).toContain("No library was found");
    expect(button(wrapper).attributes("disabled")).toBeUndefined();
    expect(button(wrapper).text()).toBe("Create a library");
  });

  it("adds the server's details to a failure to create the library", async () => {
    const wrapper = await showNewInstall(() =>
      Promise.resolve(
        json(
          {
            error: "library_creation_failed",
            message: "The library could not be created: No space left on device",
          },
          500,
        )(),
      ),
    );

    await button(wrapper).trigger("click");
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toContain(
      "Details: The library could not be created: No space left on device",
    );
  });
});

describe("a long library", () => {
  const count = 20_000;
  const rowHeight = 48;

  // jsdom has no layout: every element is 0 pixels high, and the window
  // never scrolls. Rows are given a height, and scrolling sets scrollY.
  function scrollTo(y: number): void {
    vi.spyOn(window, "scrollY", "get").mockReturnValue(y);
    window.dispatchEvent(new Event("scroll"));
  }

  it("keeps only the rows near the visible ones in the page", async () => {
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(rowHeight);
    const tracks = Array.from({ length: count }, (_, index) => track(index + 1));

    const wrapper = await showLibrary(tracks);

    expect(wrapper.get("[role=table]").attributes("aria-rowcount")).toBe(String(count + 1));
    const top = rowTexts(wrapper);
    expect(top[0]?.[0]).toBe("Title 1");
    expect(top.length).toBeGreaterThan(0);
    expect(top.length).toBeLessThan(100);
  });

  it("shows the last track when scrolled to the end", async () => {
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(rowHeight);
    const tracks = Array.from({ length: count }, (_, index) => track(index + 1));
    const wrapper = await showLibrary(tracks);

    scrollTo(count * rowHeight - window.innerHeight);
    await flushPromises();

    const end = rowTexts(wrapper);
    expect(end.length).toBeLessThan(100);
    expect(end.at(-1)?.[0]).toBe(`Title ${String(count)}`);
    const lastRow = wrapper.findAll("[role=row]").at(-1);
    expect(lastRow?.attributes("aria-rowindex")).toBe(String(count + 1));
  });
});
