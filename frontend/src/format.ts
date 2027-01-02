import type { components } from "./api/schema";

// How values are written on screen, defined once.

/** A length in seconds as `m:ss`, or `h:mm:ss` for an hour or more. */
export function formatLength(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const rest = String(whole % 60).padStart(2, "0");
  return hours > 0
    ? `${String(hours)}:${String(minutes).padStart(2, "0")}:${rest}`
    : `${String(minutes)}:${rest}`;
}

/** A count with its noun, such as `1 track` or `3 tracks`. */
export function formatCount(count: number, singular: string, plural = `${singular}s`): string {
  return `${String(count)} ${count === 1 ? singular : plural}`;
}

/** A folder of the inbox as the API names it; the inbox itself is `.`. */
export function formatFolder(path: string): string {
  return path === "." ? "Inbox" : path;
}

/** An album's folders, or the albums an import was started with by theirs. */
export function formatFolders(paths: string[]): string {
  return paths.map(formatFolder).join(", ");
}

/** What an import was started with: one album's folder, or how many albums. */
export function formatChosen(chosen: string[]): string {
  return chosen.length === 1 ? formatFolders(chosen) : formatCount(chosen.length, "album");
}

const dateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

/** A moment the server gives (ISO 8601) as its day, such as `24 Dec 2026`, in UTC. */
export function formatDate(moment: string): string {
  return dateFormat.format(new Date(moment));
}

type TagValue = components["schemas"]["TagValue"];

/** A tag's value as read from a file: a list's values joined, a flag as yes. */
export function formatTagValue(value: TagValue | null): string | null {
  if (value === null) {
    return null;
  }
  if (Array.isArray(value)) {
    return value.join("; ");
  }
  if (typeof value === "boolean") {
    return value ? "yes" : "no";
  }
  return String(value);
}

type LeftOutReason = components["schemas"]["LeftOutFile"]["reason"];

/** Why the import leaves a file out, as the owner reads it. */
export const leftOutReasons = {
  not_audio: "not audio",
  no_extension: "no file extension: Beets would write a renamed copy into the inbox",
  mp3_in_wav: "MP3 audio in a WAV file: rename or convert it to .mp3",
  unreadable: "audio that can't be read",
  outside_inbox: "a link to a file outside the inbox",
  no_track_in_release: "the release has no track for it",
} as const satisfies Record<LeftOutReason, string>;

type AlbumTag = components["schemas"]["AlbumTagChange"]["tag"];

/** An album tag an import compares, by its Beets name. */
export const albumTagLabels = {
  albumartist: "Album artist",
  album: "Album",
  year: "Year",
  label: "Label",
  country: "Country",
  media: "Media",
  albumdisambig: "Disambiguation",
  catalognum: "Catalogue number",
} as const satisfies Record<AlbumTag, string>;

// Beets' names for the parts of a release's distance from the files.
const penaltyLabels: Partial<Record<string, string>> = {
  data_source: "metadata source",
  artist: "artist",
  album: "album title",
  media: "media",
  mediums: "number of discs",
  year: "year",
  country: "country",
  label: "label",
  catalognum: "catalogue number",
  albumdisambig: "disambiguation",
  album_id: "release ID",
  tracks: "the tracks' titles, numbers and lengths",
  missing_tracks: "tracks with no file",
  unmatched_tracks: "files with no track",
};

/** A penalty behind a match, in words. A name Beets' own scoring doesn't use, from a plugin, is shown as it is. */
export function penaltyLabel(name: string): string {
  return penaltyLabels[name] ?? name;
}
