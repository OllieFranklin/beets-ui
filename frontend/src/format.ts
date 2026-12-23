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
