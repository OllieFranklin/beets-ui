import { FetchFailedError } from "../api/client";
import type { components } from "../api/schema";

// How a failed API request becomes the message the owner sees. Every screen
// shows API errors through `errorMessage`, so the same failure reads the same
// way everywhere. See engineering/server-state.md#errors.

type LibraryUnavailable = components["schemas"]["LibraryUnavailable"];
type InvalidLibraryData = components["schemas"]["InvalidLibraryData"];
type LibraryCreationUnavailable = components["schemas"]["LibraryCreationUnavailable"];
type LibraryCreationRefused = components["schemas"]["LibraryCreationRefused"];
type LibraryCreationFailed = components["schemas"]["LibraryCreationFailed"];
type InboxUnavailable = components["schemas"]["InboxUnavailable"];
type ImportUnavailable = components["schemas"]["ImportUnavailable"];
type ImportRefused = components["schemas"]["ImportRefused"];
type AnswerRefused = components["schemas"]["AnswerRefused"];

/**
 * A documented error body with only a code and a message. One object type
 * whose code is a union, rather than a union of the bodies: a body is built
 * from a code checked at run time, and TypeScript checks such an object
 * against a union of objects only up to 25 codes.
 */
type MessageBody = {
  error: (
    | LibraryUnavailable
    | LibraryCreationUnavailable
    | LibraryCreationRefused
    | LibraryCreationFailed
    | InboxUnavailable
    | ImportUnavailable
    | ImportRefused
    | AnswerRefused
  )["error"];
  message: string;
};

/** An error body the API documents, told apart by its `error` code. */
export type ErrorBody = MessageBody | InvalidLibraryData;

/** A documented error code. */
export type ErrorCode = ErrorBody["error"];

/** Why a request failed. */
export type Failure =
  /** No response: the server is down or unreachable. */
  | { kind: "network" }
  /** A failure with no error body the API documents, such as a proxy's 502. */
  | { kind: "http"; status: number }
  /**
   * A response that says it succeeded, but whose body beets-ui can't read,
   * such as a proxy's login page in place of the API.
   */
  | { kind: "unreadable" }
  /** A documented error. */
  | { kind: "api"; body: ErrorBody };

/** What a query throws when its request fails. */
export class ApiError extends Error {
  readonly failure: Failure;

  constructor(failure: Failure, options?: ErrorOptions) {
    super(`API request failed: ${failure.kind}`, options);
    this.name = "ApiError";
    this.failure = failure;
  }
}

// Every code of an error body with only a code and a message. `satisfies`
// fails the type check when the backend adds a code, until it is listed here.
const messageBodyCodes = {
  config_dir_not_configured: true,
  config_dir_not_found: true,
  config_dir_not_writable: true,
  music_dir_not_configured: true,
  music_dir_not_found: true,
  music_dir_not_writable: true,
  inbox_dir_not_configured: true,
  inbox_dir_not_found: true,
  library_not_found: true,
  library_not_writable: true,
  library_exists: true,
  music_dir_not_empty: true,
  library_creation_failed: true,
  library_schema_mismatch: true,
  library_newer_than_beets: true,
  library_migration_unsupported: true,
  library_backup_failed: true,
  library_migration_failed: true,
  library_unreadable: true,
  no_albums_chosen: true,
  album_repeated: true,
  album_not_in_inbox: true,
  album_name_not_usable: true,
  import_running: true,
  cleanup_pending: true,
  not_waiting: true,
  album_not_current: true,
  not_reviewing: true,
  review_waiting: true,
  candidate_not_found: true,
  duplicate_action_required: true,
  duplicate_action_not_needed: true,
  revision_not_current: true,
  blank_search: true,
  invalid_release_id: true,
  blank_tag: true,
  invalid_number: true,
  track_not_found: true,
  tag_not_editable: true,
  invalid_value: true,
  copy_unreadable: true,
} satisfies Record<MessageBody["error"], true>;

function isMessageBodyCode(code: string): code is MessageBody["error"] {
  return Object.hasOwn(messageBodyCodes, code);
}

function isNumberOrNull(value: unknown): value is number | null {
  return value === null || typeof value === "number";
}

function isStringOrNull(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

/**
 * The documented error in a response body, or null. The body is checked, not
 * trusted: a proxy in front of the server can answer with anything.
 */
function documentedBody(body: unknown): ErrorBody | null {
  if (typeof body !== "object" || body === null || !("error" in body) || !("message" in body)) {
    return null;
  }
  const { error: code, message } = body;
  if (typeof code !== "string" || typeof message !== "string") {
    return null;
  }
  if (isMessageBodyCode(code)) {
    return { error: code, message };
  }
  if (code === "invalid_library_data" && "item_id" in body && "field" in body) {
    const { item_id, field } = body;
    if (isNumberOrNull(item_id) && isStringOrNull(field)) {
      return { error: code, message, item_id, field };
    }
  }
  return null;
}

/**
 * The error to throw for a response with this status and body that had no
 * data: a failure, or a success with an empty body.
 */
export function responseError(status: number, body: unknown): ApiError {
  if (status >= 200 && status < 300) {
    return new ApiError({ kind: "unreadable" });
  }
  const documented = documentedBody(body);
  return new ApiError(
    documented === null ? { kind: "http", status } : { kind: "api", body: documented },
  );
}

/**
 * Sends a request, turning what it throws into an ApiError: no response at
 * all, or a response whose body couldn't be read (the client parses a
 * successful body itself, and throws if it isn't JSON).
 */
export async function send<Result>(request: () => Promise<Result>): Promise<Result> {
  try {
    return await request();
  } catch (cause: unknown) {
    throw new ApiError(
      cause instanceof FetchFailedError ? { kind: "network" } : { kind: "unreadable" },
      { cause },
    );
  }
}

// The server's message gives the details the owner needs, such as which
// columns differ or the backup's file name. It never includes a host path.
function withDetails(summary: string, details: string): string {
  return `${summary} Details: ${details}`;
}

function bodyMessage(body: ErrorBody): string {
  switch (body.error) {
    case "config_dir_not_configured":
      return "beets-ui has no config folder set. Set BEETS_UI_CONFIG_DIR to the folder that holds the library, and restart beets-ui.";
    case "config_dir_not_found":
      return "beets-ui can't open its config folder. Check that the folder holding your library is mounted as /config, and that beets-ui's user can read it.";
    case "config_dir_not_writable":
      return "beets-ui can't write to its config folder, so it can't create the library there. Check that beets-ui's user (PUID and PGID) can write to the folder mounted as /config.";
    case "music_dir_not_configured":
      return "beets-ui has no music folder set. Set BEETS_UI_MUSIC_DIR to the folder that holds your music, and restart beets-ui.";
    case "music_dir_not_found":
      return "beets-ui can't open its music folder. Check that the folder holding your music is mounted as /music, and that beets-ui's user can read it.";
    case "music_dir_not_writable":
      return "beets-ui can't write to its music folder, which imports copy files into. Check that beets-ui's user (PUID and PGID) can write to the folder mounted as /music.";
    case "inbox_dir_not_configured":
      return "beets-ui has no inbox folder set. Set BEETS_UI_INBOX_DIR to the folder that holds the music to import, and restart beets-ui.";
    case "inbox_dir_not_found":
      return "beets-ui can't open its inbox folder. Check that the folder holding the music to import is mounted as /inbox, and that beets-ui's user can read it.";
    case "library_not_writable":
      return "beets-ui can't write to the library, which imports add albums to. Check that beets-ui's user (PUID and PGID) can write to library.db and to the folder mounted as /config.";
    case "no_albums_chosen":
      return "Choose at least one album to import.";
    case "album_repeated":
      return withDetails("An album was chosen twice, so nothing was imported.", body.message);
    case "album_not_in_inbox":
      return withDetails(
        "An album you chose is no longer in the inbox as it was, so nothing was imported. Reload the page to see what is there now.",
        body.message,
      );
    case "album_name_not_usable":
      return withDetails(
        "beets-ui can't import an album from a folder with that name, so nothing was imported.",
        body.message,
      );
    case "import_running":
      return "Another import is running. Finish or stop it before starting a new one.";
    case "cleanup_pending":
      return withDetails(
        "An album an earlier import left half-imported hasn't been cleaned up yet, so beets-ui won't start another import. Restarting beets-ui tries the cleanup again.",
        body.message,
      );
    case "not_waiting":
      return "Nothing waits for an answer any more: it may have been answered in another tab. The import is shown as it is now.";
    case "album_not_current":
      return "That album no longer waits for an answer: it may have been answered in another tab. The import is shown as it is now.";
    case "not_reviewing":
      return "That album hasn't been added to the library yet, so there is nothing to keep or remove. The import is shown as it is now.";
    case "review_waiting":
      return "That album is already in the library, waiting in its review: keep it or remove it. The import is shown as it is now.";
    case "candidate_not_found":
      return "That release is no longer offered for the album. The import is shown as it is now: choose again.";
    case "duplicate_action_required":
      return "The library already has this album. Choose whether to replace it or keep both, then add it again.";
    case "duplicate_action_not_needed":
      return "The library doesn't have this album any more, so there is nothing to replace or keep. The import is shown as it is now: add it again.";
    case "revision_not_current":
      return "The releases offered for the album have changed, so nothing was added. They are shown as they are now: choose again.";
    case "blank_search":
      return "Give both an artist and an album to search for.";
    case "invalid_release_id":
      return "That isn't a MusicBrainz release ID or link. Copy the link of the release's page on musicbrainz.org, or the ID at its end.";
    case "blank_tag":
      return withDetails("That tag can't be left empty, so nothing was changed.", body.message);
    case "invalid_number":
      return withDetails(
        "Years must be from 1 to 9999, and track and disc numbers from 1 to 65535, or empty, so nothing was changed.",
        body.message,
      );
    case "track_not_found":
      return "One of the edited tracks is no longer in the album, so nothing was changed. The import is shown as it is now: edit again.";
    case "tag_not_editable":
      return withDetails(
        "One of the edited tags can't be edited, so nothing was changed.",
        body.message,
      );
    case "invalid_value":
      return withDetails(
        "One of the edits isn't a value its tag can hold, so nothing was changed.",
        body.message,
      );
    case "copy_unreadable":
      return withDetails(
        "One of the album's files in the music folder can't be read, so its tags can't be edited and nothing was changed. Discard your edits to keep the album as it is.",
        body.message,
      );
    case "library_not_found":
      return "There is no library in the config folder. Check that the folder holding your library.db is mounted as /config.";
    case "library_exists":
      return "The config folder already has a library, so beets-ui didn't create another. Reload the page to see it.";
    case "music_dir_not_empty":
      return "The music folder already has files in it, so this doesn't look like a new install, and beets-ui won't create an empty library. Check that the folder holding your library.db is mounted as /config.";
    case "library_creation_failed":
      return withDetails(
        "beets-ui couldn't create the library, and left nothing behind. The server's log has more.",
        body.message,
      );
    case "library_schema_mismatch":
      return withDetails(
        "The library's database isn't in the form this version of Beets expects, so beets-ui won't read it. Restarting beets-ui migrates it, after taking a backup.",
        body.message,
      );
    case "library_newer_than_beets":
      return withDetails(
        "A newer version of Beets wrote the library, so beets-ui neither reads nor changes it. Update beets-ui.",
        body.message,
      );
    case "library_migration_unsupported":
      return withDetails(
        "The library needs migrating in a way beets-ui can't do yet, so it was left unchanged.",
        body.message,
      );
    case "library_backup_failed":
      return withDetails(
        "The library needs migrating, but beets-ui couldn't back it up first, so it was left unchanged. Make sure the config folder is writable, and restart beets-ui.",
        body.message,
      );
    case "library_migration_failed":
      return withDetails(
        "Migrating the library failed, and it may be partly changed. To undo it, stop beets-ui and replace library.db with the backup named below.",
        body.message,
      );
    case "library_unreadable":
      return withDetails("The library couldn't be read. The server's log has more.", body.message);
    case "invalid_library_data":
      return withDetails(
        "A track in the library has a value beets-ui can't read, so no tracks are shown.",
        body.message,
      );
  }
}

/** The documented error code of an error thrown by a query, or null if it has none. */
export function errorCode(error: Error): ErrorCode | null {
  return error instanceof ApiError && error.failure.kind === "api"
    ? error.failure.body.error
    : null;
}

/** The message to show for an error thrown by a query. */
export function errorMessage(error: Error): string {
  if (!(error instanceof ApiError)) {
    return `Something went wrong in beets-ui: ${error.message}`;
  }
  const { failure } = error;
  switch (failure.kind) {
    case "network":
      return "Couldn't reach the server. Check that beets-ui is running, then reload the page.";
    case "http":
      return `The server failed (HTTP ${String(failure.status)}) without saying why. The server's log has more.`;
    case "unreadable":
      return "The server answered, but not with anything beets-ui can read. If beets-ui is behind a proxy or a login page, check that /api reaches beets-ui itself.";
    case "api":
      return bodyMessage(failure.body);
  }
}
