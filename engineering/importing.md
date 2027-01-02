# Importing

How beets-ui imports albums from the inbox into the library, how an import
waits for an answer about each album, and how it reviews each album it
saves. Read this before changing the
import's modules in the library adapter (`backend/src/beets_ui/library/`,
listed in [backend.md](backend.md#module-layout)), the `/api/import`
endpoints, or the fake metadata source and network guard tests use. How an
album an import left half-imported is cleaned up is in
[import-recovery.md](import-recovery.md). How beets-ui uses Beets in
general, and what it trusts Beets with, is in [beets.md](beets.md).

## Running an import

`POST /api/import` imports the chosen albums of the inbox, each named by the
folder it starts in, as the listing ([inbox-listing.md](inbox-listing.md))
gives it. It is one import, as `beet import a b c` would be, without the
albums you didn't choose ([Chosen albums](#chosen-albums)): each is looked up
and then waiting for an answer, and once saved, waiting in its
[review](import-review.md). `Importer` runs it as a Beets
`ImportSession` on a background thread and returns at once.
`GET /api/import` reports it, and `POST /api/import/answer` answers the album
that waits. One import runs at a time; an import waiting on a question or a review counts
as running.

- **Before starting**, everything that can be checked is: the areas (as for
  reading), that the music folder, the config folder and the library can be
  written (by creating a temporary file, and opening the library for
  writing, because Beets adds an album before copying it), the albums
  ([Chosen albums](#chosen-albums)), no import running, no album still to be cleaned up
  ([import-recovery.md](import-recovery.md)), and the library's schema.
  Beets migrates a library it opens for writing, so a library that needs
  migrating is refused, as for reading; only startup migrates. The library
  is then opened in SQLite's read-write mode, which never creates a missing
  file. Nothing is written before the import starts. The first import loads
  Beets' plugins (`load_plugins` in `config.py`), once per process, because
  Beets keeps them globally: `musicbrainz`, with genres. Beets only logs a
  plugin it cannot load; `load_plugins` raises.
- **The pipeline.** `_Session.run` (`session.py`) builds Beets' pipeline for an autotagged
  import without plugin stages, as `ImportSession.run` would: a reader, then
  Beets' own `lookup_candidates`, `user_query` and `manipulate_files` stages
  (from `beets.importer.stages`, which Beets does not export). It runs on one
  thread, as Beets runs it with `threaded: no`, so each album goes through
  every stage before the next is read, and only one album is ever saving.
  After its answer, each album is added to the library and its files copied
  into the music area at the configured paths. Tags are written into the
  copies only for an applied candidate, or for the files' own tags once
  edited ([question-revisions.md](question-revisions.md#editing-the-files-own-tags)); a file the release has no track for
  is not imported, and is reported as left out (`no_track_in_release`). A
  write that fails fails the import, and the album is cleaned up like any
  other failure while saving: Beets' `Item.try_write` would only log it,
  leaving the library and the file disagreeing, so the reader's
  `_ImportedItem` overrides it to raise. With its own tags, unedited, the
  files are copied unchanged, and written only if you edit them in the
  review ([import-review.md](import-review.md#editing)).
  An album already in the library is replaced, kept beside, or skipped, as
  the answer decides ([import-duplicates.md](import-duplicates.md)).
- **Looking up.** Beets asks each metadata source plugin for releases, and
  sorts them by distance, best first. A source that fails raises, because
  `raise_on_error` is forced on: `AlbumTask.lookup_candidates` logs it, and
  the album waits with no candidates and a `lookup_error` naming the
  exception's type. Beets' default only logs it, so the album would look like
  one MusicBrainz does not know. MusicBrainz' client retries for about 30 s
  before failing when the server cannot be reached or answers 429 or 5xx;
  other error statuses fail at once. Which server it calls is set by
  `BEETS_UI_MUSICBRAINZ_URL` ([beets.md](beets.md#configuration)).
- **The reader is beets-ui's.** Beets' own reader
  (`ImportTaskFactory.read_item`) writes into the inbox for two kinds of
  file: it runs `ffprobe` on a file without an extension and writes a copy
  with one, and it writes the MP3 stream of a WAV file holding MP3 audio next
  to it and deletes the WAV. Both would change the inbox, fail on a
  read-only one, and `ffprobe` is not in the image. `read_albums` in
  `inbox.py` groups files into albums with Beets' own `albums_in_dir` and
  reads each with `Item.from_path`, which only reads; the import's
  `read_tasks` turns each chosen album into a Beets task, and the listing
  ([inbox-listing.md](inbox-listing.md)) describes it. Every file
  not imported is reported against its album with a `LeftOutReason`
  (`models/imports.py`); `mp3_in_wav` is detected as Beets does, with
  mutagen. Files in a
  folder with no importable audio belong to no album, and are reported on
  the import itself. Reported paths are relative to the inbox; bytes of a
  name that is not valid UTF-8 are escaped (`caf\xe9.jpg`), so the status
  is always valid JSON.
- **Results.** Each album reports its result when Beets finalizes it
  (`AlbumTask.finalize`), after its review, one of the result models in
  `models/import_results.py`. An imported album says which tags it was added
  with: a candidate's, its files' own, or its files' own as edited
  (`own_edited`), and whether you then edited it in its review (`edited`).
  A chosen album the reader no longer finds has no task, so the reader
  reports it (`not_found`).
  An exception from Beets fails the import, with a
  message that names its type (and an `OSError`'s reason) but no host path;
  the server log has it in full. The status lives in memory: after a restart
  there is no last import, unless the restart interrupted one.
- **Reads while importing.** The library keeps SQLite's default rollback
  journal. A writer blocks readers only while it commits; then a reader
  waits, for up to the lock timeout (Beets' `timeout` setting, 5 s by
  default). The import's writes are short
  transactions (adding an album, storing a track's new path), so
  `GET /api/tracks` keeps working, and shows the new tracks once the import
  has finished. `test_api_import.py` reads throughout an import, and while
  another connection holds the write lock.

## Chosen albums

`choose_albums` in `chosen_albums.py` checks the albums a request names, and
works out the folders to hand to Beets, before anything is imported. It
groups the whole inbox with Beets' own `albums_in_dir`, which lists folders
and opens no file, and then opens only as many files as it takes to tell an
album from a folder with no audio.

- **A name is compared, never opened.** Each has to equal the first folder of
  an album found in the inbox now, as the listing reports it. So an absolute
  path, `..`, or a link out of the inbox is just a name no album has
  (`album_not_in_inbox`), as is an album that has gone since it was listed.
- **The folders handed to Beets** are, for each album, the highest folder
  whose albums are all chosen. When there is none, it is the lowest folder
  that splits no album. Beets' grouping depends on where it starts: a
  multi-disc album's `CD1` read alone is half the album, and sibling disc
  folders (`Album Disc 1`, `Album Disc 2`) are one album only when read from
  their parent. Below a folder that no album lies partly inside, Beets finds
  the same albums as when it reads the whole inbox. A folder inside another
  that is handed over is left out, or it would be read twice.
- **The rest are dropped** by `read_tasks`, the import's reader: an album not
  chosen is never made into a Beets task, so nothing in Beets sees it. It has
  no lookup, question or result, and its files are not reported as left out.
  Beets' own event for this (`import_task_created`) isn't needed.
- **Files in no album** are reported on the import (`left_out`) when they are
  in a folder handed to Beets. The inbox page lists all of them.
- **The order** is the inbox's, which is Beets', whatever order the request
  gives. The status names the chosen albums in it (`chosen`).

`test_api_import_chosen_albums.py` covers the folders handed over, and what
is asked about and imported.

## Waiting for an answer

Where `beet` asks in the terminal, Beets calls `choose_match`, on the
import's one thread, after the album is looked up and before it is added.
`_Session.choose_match` converts the candidates into strict models
(`Candidate`: artist, album, year, track count, the match as
`(1 − distance) × 100` rounded as `beet` shows it, the data source, label,
country, media and catalogue number, its penalties and its
[detail](match-detail.md); no Beets object or `Any`), works out the detail of
the files' own tags (`own_tags`), publishes the question, and blocks on a
`threading.Event` until an answer arrives. The album before it has finished
saving by then, and the album after it is not looked up yet.

Each question carries the album's folders, the files in them the reader
left out (a candidate's answer may leave out more: files its release has no
track for), its candidates and any `lookup_error`, and `album`, the album's
number, counted across every import since the app started. It starts
from the time the app started, in milliseconds (a safe integer in
JavaScript), not from 1, so an album of an earlier run of the app never
shares a number with one of this run. An answer names it, so an answer
meant for an album that no longer waits, in this import, an earlier one or
before a restart (a page left open across it), is refused rather than
applied to another album. This matters most for `remove` in a review. Tests
read an album's number from its question, never assume it. `apply` with a candidate's index returns that `AlbumMatch` (Beets'
`APPLY`), `as_is` returns `ASIS`, `skip` returns `SKIP`. Each answer is checked and handed over under one lock,
so a refused answer changes nothing.

An `apply` or `as_is` answer also decides about the chosen option's
duplicates, if it has any ([import-duplicates.md](import-duplicates.md)).

### Changing the question

Some answers change the question instead of deciding about the album: a
search, a release ID and a rescan look it up again, and editing the files'
own tags changes what they would store. The album then waits again, with a
new revision of its question, which answers that add the album name. How:
[question-revisions.md](question-revisions.md).

**Stop** answers `SKIP` for the waiting album and for every album after it,
which are not looked up any more, so each is reported as `not_imported` and
the import ends as `stopped`. Beets' own way, raising `ImportAbortError`,
would end it without reporting them. In Beets' threaded pipeline it also
drops albums already added and queued for copying, leaving them
half-imported; `beet` has that problem. An album already saved is kept: Stop
during its review keeps it, and a stop while an album saves reaches its
review as a keep, so that album is not reviewed.

**Shutting down** stops the import the same way: the app's lifespan calls
`Importer.shutdown`, which waits up to 10 s (`SHUTDOWN_TIMEOUT` in
`app.py`, inside Compose's 15 s grace) for it to end. An import waiting on a
question or a review ends at once; an album in its review is kept. One looking an album up again ends once that lookup has finished:
the album is not asked about again, and is not imported.

## The review

Once an album is saved, the import waits in its review, to keep it, with any
edits to its tags, or remove it, before it goes on. How, and what it compares,
is in
[import-review.md](import-review.md).

## Tests

No test reaches MusicBrainz.

- **The fake metadata source.** `backend/tests/beets_plugins/fakesource.py`
  is a `MetadataSourcePlugin` offering the releases in `tests.releases.RELEASES`
  by the searched artist: for the Pastel Blues files a close match (whose
  title spells an apostrophe differently from the file's), a release with a
  track that has no file, and a poor match, and for an album a test builds,
  a release with fewer tracks than its files. It fails for one artist.
  It records the artist of each search (`searched` in
  `tests/fake_source.py`), so a test can see which albums were looked up.
  It looks a release up by its ID, given bare or as a link, which it reads
  through Beets' own `extract_release_id` with a pattern the plugin adds
  for its source, and fails for one ID. It searches by artist alone, as at
  first: filtering by album too would drop the poor match the other tests
  need. A test can hold its searches (`searches_open` in
  `tests/fake_source.py`) to stop the app while one runs.
  `tests/conftest.py` names it in place of `musicbrainz`, with its folder in
  `pluginpath`, before any import loads plugins (`tests/fake_source.py`).
  `pluginpath` is otherwise forced empty and the production image holds
  `backend/src` alone, so production cannot load it.
  `test_beets_isolation.py` checks that beets-ui loads `musicbrainz` with
  genres, and that a config file cannot add the fake.
- **The network guard.** An autouse fixture in `tests/conftest.py` fails a
  test that connects to, or looks up, a host other than this machine, even if
  the code that tried caught the error.
- **End to end.** The end-to-end apps run on an internal Compose network
  with no route out. `e2e-app` and `e2e-app-mapped` look albums up on
  `e2e-musicbrainz`, a stub (`e2e/stub/musicbrainz.ts`, run from the
  Playwright image) that answers every request at once with `400`, which
  Beets neither retries nor reads as "not found", and logs each request's
  method and path. So each lookup fails at once, and the album waits with no
  candidates and a `lookup_error`. The Playwright tests answer with the
  files' own tags, and the API tests check the failure is reported. They run
  on Playwright's default timeouts: a lookup that reached musicbrainz.org
  instead would take Beets' 30 s of retries and fail them. The stub serves
  no releases, so candidates are tested only in the backend and component
  tests, and the path where MusicBrainz cannot be reached at all is left to
  Beets.

## API errors

`POST /api/import` reports the library's errors as `GET /api/tracks` does
([beets.md](beets.md#api-errors)). It also refuses with 503
`music_dir_not_configured`, `music_dir_not_found`, `music_dir_not_writable`,
`inbox_dir_not_configured`, `inbox_dir_not_found` or `library_not_writable`,
400 `no_albums_chosen`, `album_repeated` or `album_name_not_usable`, 404
`album_not_in_inbox`, and 409 `import_running` or
`cleanup_pending`. `POST /api/import/answer` refuses with 409 `not_waiting`,
`album_not_current`, `revision_not_current`, `duplicate_action_required`,
`duplicate_action_not_needed`, `not_reviewing` (keep or remove while a
question waits) or `review_waiting` (a question's answer while a review
waits) or `copy_unreadable` (a review's edits while a copy can't be read), 404
`candidate_not_found` or `track_not_found`, 400 `blank_search`,
`invalid_release_id`, `blank_tag`, `invalid_number`, `tag_not_editable` or
`invalid_value`, and 422 for a malformed answer.
Messages never include a host path.

## Consequences and limitations

- The import relies on Beets internals beyond the plugin surface: its
  pipeline stages, `ImportTask.add`, `lookup_candidates`,
  `manipulate_files`, `finalize` (skipped for a removed album),
  `Item.writable_media_fields`, `Album.item_keys`, `TYPE_BY_FIELD` (each
  tag's type), `Item.write`, `destination` and `move`, `Album.move_art`, `set_choice`, `find_duplicates` and
  `remove_duplicates`, `ImportSession.choose_match` and
  `get_duplicate_action`,
  `albums_in_dir`, and the listener registry. A Beets upgrade must be checked
  against the `test_api_import*.py` and `test_import_recovery*.py` tests.
- Albums are looked up one at a time, after the album before them is
  answered and saved, not ahead while you decide. The one thread keeps only
  one album saving, which the record depends on.
- The albums chosen are checked when the import starts, and read when their
  turn comes. If the inbox has changed by then so that no album starts in
  the folder one was chosen by, because its files are gone or Beets groups
  them differently, it is not asked about. It is reported as `not_found`
  once the other albums have finished.
- Shutting down waits 10 s for an album being saved; one that takes longer is
  cut off at exit, and cleaned up at the next startup. A lookup in progress
  cannot be interrupted: Beets runs lookups on `concurrent.futures` threads,
  which Python joins at exit, so shutting down during one can take MusicBrainz'
  30 s of retries, longer than Compose's grace period.
- A read waits for an import's commit for at most the lock timeout, then fails with
  `library_unreadable`. Commits that long are not expected at this size.
- The record survives a stopped process, not a power cut: the folder is not
  synced after the rename.
- Removing empty folders, in a cleanup or a removal, can remove an empty
  folder that was there before the import. A folder holding only clutter such as `.DS_Store` is kept.
- Replacing deletes the old album's files for good. If saving the new album
  is interrupted after that, the cleanup removes the new album too, and the
  old one is already gone: the backup it takes holds library rows only, and
  is taken after the removal. The report names the album replaced. Beets
  removes it a track at a time, so one interrupted part-way is left partly
  in the library.
- Plugin import stages, and Beets' `import_begin` event, are not run: no
  loaded plugin has any.
