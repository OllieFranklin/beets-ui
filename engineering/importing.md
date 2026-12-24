# Importing

How beets-ui imports albums from the inbox into the library, how an import
waits for an answer about each album, and how it cleans up an album an
import left half-imported. Read this before changing the import's modules
in the library adapter (`backend/src/beets_ui/library/`, listed in
[backend.md](backend.md#module-layout)), `recovery.py` or `backup.py`
there, the `/api/import` endpoints, or the fake
metadata source and network guard tests use. How beets-ui uses Beets in
general, and what it trusts Beets with, is in [beets.md](beets.md).

## Running an import

`POST /api/import` imports a folder of the inbox, given relative to it, as
`beet import <folder>` would: every album Beets finds in it, each looked up
and then waiting for an answer. `Importer` runs it as a Beets
`ImportSession` on a background thread and returns at once.
`GET /api/import` reports it, and `POST /api/import/answer` answers the album
that waits. One import runs at a time; a waiting import counts as running.

- **Before starting**, everything that can be checked is: the areas (as for
  reading), that the music folder, the config folder and the library can be
  written (by creating a temporary file, and opening the library for
  writing, because Beets adds an album before copying it), the folder (not
  absolute, no `..`, inside the inbox after resolving links, an existing
  folder), no import running, no album still to be cleaned up
  ([Interrupted imports](#interrupted-imports)), and the library's schema.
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
  copies only for an applied candidate; a file the release has no track for
  is not imported, and is reported as left out (`no_track_in_release`). A
  write that fails fails the import, and the album is cleaned up like any
  other failure while saving: Beets' `Item.try_write` would only log it,
  leaving the library and the file disagreeing, so the reader's
  `_ImportedItem` overrides it to raise. With its own tags, the files are
  copied unchanged.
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
  `read_tasks` turns each album into a Beets task, and the listing
  ([inbox-listing.md](inbox-listing.md)) describes it. Every file
  not imported is reported against its album with a `LeftOutReason`
  (`models/imports.py`); `mp3_in_wav` is detected as Beets does, with
  mutagen. Files in a
  folder with no importable audio belong to no album, and are reported on
  the import itself. Reported paths are relative to the inbox; bytes of a
  name that is not valid UTF-8 are escaped (`caf\xe9.jpg`), so the status
  is always valid JSON.
- **Results.** Each album reports its result when Beets finalizes it
  (`AlbumTask.finalize`), one of the result models in `models/imports.py`.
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
number, from 1, counted across every import since the app started. An
answer names it, so an answer meant for an album that no longer waits, in
this import or an earlier one, is refused rather than applied to another
album. `apply` with a candidate's index returns that `AlbumMatch` (Beets'
`APPLY`), `as_is` returns `ASIS`, `skip` returns `SKIP`. Each answer is checked and handed over under one lock,
so a refused answer changes nothing.

An `apply` or `as_is` answer also decides about the chosen option's
duplicates, if it has any ([import-duplicates.md](import-duplicates.md)).

**Stop** answers `SKIP` for the waiting album and for every album after it,
which are not looked up any more, so each is reported as `not_imported` and
the import ends as `stopped`. Beets' own way, raising `ImportAbortError`,
would end it without reporting them. In Beets' threaded pipeline it also
drops albums already added and queued for copying, leaving them
half-imported; `beet` has that problem.

**Shutting down** stops the import the same way: the app's lifespan calls
`Importer.shutdown`, which waits up to 10 s (`SHUTDOWN_TIMEOUT` in
`app.py`, inside Compose's 15 s grace) for it to end. A waiting import ends
at once.

## Tests

No test reaches MusicBrainz.

- **The fake metadata source.** `backend/tests/beets_plugins/fakesource.py`
  is a `MetadataSourcePlugin` offering the releases in `tests.seed.RELEASES`
  by the searched artist: for the Pastel Blues files a close match (whose
  title spells an apostrophe differently from the file's), a release with a
  track that has no file, and a poor match, and for an album a test builds,
  a release with fewer tracks than its files. It fails for one artist.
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

## Interrupted imports

Saving an album takes several steps in Beets 2.15. After the answer,
`user_query` adds the album and its tracks to the library, with paths still pointing at the inbox
originals. `manipulate_files` then copies each file into the music area,
storing each track's new path straight after its copy, and finally sends
`import_task_files`, whose handlers (`fetchart`'s `cover.jpg`, `embedart`,
`scrub`; none of them is loaded yet) finish the album. A restart, a crash or a
failure anywhere in between leaves the album half-imported, and importing
it again finds it as a duplicate of the broken one. `beet import` has the
same gap.

The library alone cannot tell such an album apart: once its tracks point
into the music area it looks finished. Working out the copies' paths from
the path formats is not safe either: Beets adds a suffix when a path is
taken (`01 title.1.mp3`), so a worked-out path can be another album's file.
So beets-ui keeps its own record while each album saves.

- **The record** is a file in the config area, named in
  [data-locations.md](data-locations.md). `AlbumTask.add` writes it,
  naming the album's inbox folders, before Beets adds the album. In the same
  transaction as Beets' add, before it commits, it adds the album's ID,
  album artist and title. Beets commits a transaction even when an
  exception leaves it, so any failure in the add or in updating the record
  rolls the whole add back: the library never holds an album, or part of
  one, that the record does not name. The albums it replaces are added
  before Beets removes them ([import-duplicates.md](import-duplicates.md)); a record written
  before replacing was possible has none. Each copy's source and
  destination are added as Beets reports the copy finished (`item_copied`).
  The record is deleted when `manipulate_files` returns,
  after the last `import_task_files` handler. Each change writes a new file
  and renames it over the record, so a stopped
  process leaves the old record or the new one, never half of one. Paths
  are stored as their bytes, in base64, because a name may not be valid
  UTF-8.
- **Hearing about copies.** Beets sends events only to the listeners in
  `BeetsPlugin.listeners`. Beets 2.15 annotates `register_listener` so that
  no function type-checks against it, so `album_task.py` adds its listener to
  that registry directly. It is a listener, not a plugin. It finds the album being saved through a context
  variable set on the import's thread.
- **Cleanup** (`clean_up_interrupted` in `recovery.py`) runs at startup,
  after the migration, and on the import's thread as soon as an import
  fails. With no record it does nothing, and takes no backup. Otherwise it
  backs the library up, by `backup.py` as for a migration. It then deletes the copies the record lists and the album's
  art file, removes the folders in the music area left empty, removes the
  album and its tracks if Beets committed them, and deletes the record. The
  album's rows go last because they hold its art path and where its
  uncopied tracks would go: run again after stopping part-way, for example
  on a file it could not delete, the cleanup finds them and finishes the
  job.
- **What it never deletes or changes:** a file outside the music area, a file
  in the inbox, a file that a track or the art of another album points at
  (checked against the whole library after the removal), or a file the
  record does not list, other than the album's art file. A copy cut off
  half-way is not in the record, because Beets reports a copy only once it
  has finished. It is left in place: for each track whose copy is not
  recorded, the folder its path format gives is reported if it still exists.
  That folder is worked out only to be reported, never to delete anything.
- **Reporting.** The cleanup is logged, with each file deleted and the
  backup. After a restart, `GET /api/import` returns the album, with
  `"status": "interrupted"`, until the next import starts; a failed import
  reports it as `interrupted`. Either names its inbox folders (to import
  again), its album artist and title, whether the cleanup was done or failed
  and why, the folders that may hold a copy cut off half-way, and the albums
  it was replacing. Their files are gone, or partly gone: the cleanup does
  not touch them, and cannot bring them back.
- **Failure is safe.** A failed cleanup is logged and reported; the app
  starts, and the record and any backup are kept. While the record exists,
  `POST /api/import` is refused with 409 `cleanup_pending`, because the
  album would be found as a duplicate. A restart tries again. A library that
  needs migrating is not cleaned up: Beets would migrate it on opening it
  for writing.
- **An unreadable record** (truncated by a disk error, say) would fail every
  restart the same way, so it is moved aside, under a new name, and imports
  go on. The cleanup is
  reported as failed, naming that file: the album it named was not cleaned
  up, and may still be in the library. If it cannot be moved, imports stay
  refused until it is deleted by hand.

## API errors

`POST /api/import` reports the library's errors as `GET /api/tracks` does
([beets.md](beets.md#api-errors)). It also refuses with 503
`music_dir_not_configured`, `music_dir_not_found`, `music_dir_not_writable`,
`inbox_dir_not_configured`, `inbox_dir_not_found` or `library_not_writable`,
400 `invalid_folder`, 404 `folder_not_found`, and 409 `import_running` or
`cleanup_pending`. `POST /api/import/answer` refuses with 409 `not_waiting`,
`album_not_current`, `duplicate_action_required` or
`duplicate_action_not_needed`, 404 `candidate_not_found`, and 422 for a
malformed answer. Messages never include a host path.

## Consequences and limitations

- The import relies on Beets internals beyond the plugin surface: its
  pipeline stages, `ImportTask.add`, `lookup_candidates`,
  `manipulate_files`, `finalize`, `set_choice`, `find_duplicates` and
  `remove_duplicates`, `ImportSession.choose_match` and
  `get_duplicate_action`,
  `albums_in_dir`, and the listener registry. A Beets upgrade must be checked
  against the `test_api_import*.py` and `test_import_recovery*.py` tests.
- Albums are looked up one at a time, after the album before them is
  answered and saved, not ahead while you decide. The one thread keeps only
  one album saving, which the record depends on.
- Shutting down waits 10 s for an album being saved; one that takes longer is
  cut off at exit, and cleaned up at the next startup. A lookup in progress
  cannot be interrupted: Beets runs lookups on `concurrent.futures` threads,
  which Python joins at exit, so shutting down during one can take MusicBrainz'
  30 s of retries, longer than Compose's grace period.
- A read waits for an import's commit for at most the lock timeout, then fails with
  `library_unreadable`. Commits that long are not expected at this size.
- The record survives a stopped process, not a power cut: the folder is not
  synced after the rename.
- Removing empty folders can remove an empty folder that was there before
  the import. A folder holding only clutter such as `.DS_Store` is kept.
- Replacing deletes the old album's files for good. If saving the new album
  is interrupted after that, the cleanup removes the new album too, and the
  old one is already gone: the backup it takes holds library rows only, and
  is taken after the removal. The report names the album replaced. Beets
  removes it a track at a time, so one interrupted part-way is left partly
  in the library.
- Plugin import stages, and Beets' `import_begin` event, are not run: no
  loaded plugin has any.
