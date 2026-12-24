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

`POST /api/import` imports a folder of the inbox, given relative to it, as
`beet import <folder>` would: every album Beets finds in it, each looked up
and then waiting for an answer, and once saved, waiting in its
[review](#the-review). `Importer` runs it as a Beets
`ImportSession` on a background thread and returns at once.
`GET /api/import` reports it, and `POST /api/import/answer` answers the album
that waits. One import runs at a time; an import waiting on a question or a review counts
as running.

- **Before starting**, everything that can be checked is: the areas (as for
  reading), that the music folder, the config folder and the library can be
  written (by creating a temporary file, and opening the library for
  writing, because Beets adds an album before copying it), the folder (not
  absolute, no `..`, inside the inbox after resolving links, an existing
  folder), no import running, no album still to be cleaned up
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
  (`AlbumTask.finalize`), after its review, one of the result models in
  `models/import_results.py`.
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

### Looking up again

Three answers look the waiting album up again instead of deciding about it,
as `beet`'s prompt loop does: `search` with an artist and an album,
`release_id` with a release ID or link, and `rescan`. `choose_match` hands
the album to `AlbumQuestionLoop` (`relookup.py`), which asks, looks up on
the import's thread when the answer says so, and asks again, until an
answer decides. Meanwhile the import is `running`, and its status's
`looking_up` holds the question as it was, so the page can keep showing
it with no answer allowed. The album keeps its number.

- **Search and release ID** call Beets' `tag_album` with the album's files
  and the artist and album (Beets searches only with both) or the ID. A
  release ID is refused at once, with `invalid_release_id`, unless a loaded
  metadata source reads it, by Beets' `extract_release_id` with the
  source's name, as MusicBrainz' own lookup does; a blank artist or album is
  refused with `blank_search`. If the lookup finds a release, its results
  replace the candidates. If it finds none or fails, the candidates are
  kept, and the question's `kept` says why, with the failure as
  `lookup_error` would name it.
- **Rescan** reads the files directly in the album's folders again with
  the same reader (`reread_album` in `inbox.py`), so the same files are
  left out for the same reasons, without grouping the folder again. The
  task's files are replaced (and Beets' cached `source`, their tags for a
  lookup, dropped), and the album is looked up as at first, through
  `AlbumTask.lookup_candidates`; its results always replace the candidates.
  A folder with no file that can be imported keeps the album as it was,
  and `kept` lists the files found.
- **Origin.** Each candidate says how it was found: `lookup` (also after a
  rescan), `search` or `release_id`.
- **Duplicates** are worked out again for every revision of the question,
  because a search or a rescan changes the options, and the answer's
  decision is about the duplicates of the revision it answered.
- **The revision.** Each question carries a `revision`, from 1, that goes
  up whenever its candidates are replaced, which a rescan always does.
  `apply` and `as_is` name it as well as the album, and either for an
  earlier revision is refused with `revision_not_current`: a candidate's
  index from an old list never picks one from the new list, and the files'
  own tags are never added as they were before a rescan. The other answers
  do not name it: none adds the album.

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

Once an album is saved, the import waits in its review before it goes on:
`GET /api/import` reports `"status": "reviewing"` with the review
(`models/review.py`), numbered as the album's question was. `keep` and
`remove` answer it.

- **Where it waits.** `AlbumTask.finalize` waits for the answer before it
  calls Beets' own `finalize`. Beets' `manipulate_files` has copied the
  files, written their tags and run `import_task_files` by then, and
  `AlbumTask.manipulate_files` has deleted the record of the album being
  saved ([import-recovery.md](import-recovery.md)). So the album under
  review is fully saved, and a restart or a failure has nothing to clean
  up. The pipeline runs on one thread, so the next album is not read or
  looked up until the review is answered: holding the next album needs
  nothing more.
- **What it compares.** `review.py` reads each copy in the music area, and
  the inbox original it was copied from (noted before Beets copies it),
  with Beets' `Item.from_path`, which reads them with mediafile. It
  compares the tags Beets writes (`Item.writable_media_fields`), apart from
  lyrics, which come with the lyrics plugin. A value Beets reads as empty
  (an empty text, 0, false or no values) counts as no value. A tag of the
  album (`Album.item_keys`) that every track agrees on, both before and now,
  is listed once for the album; any other tag, on each track. An original
  that can no longer be read is reported on its track, with no values
  before. The page hides unchanged tags until asked.
- **Keep** reports the album as `imported`, and Beets' `finalize` runs as
  usual.
- **Remove** works like `beet remove -d` for the album (`removal.py`): its
  rows and its tracks' rows go first, in one transaction, rolled back if it
  fails, since Beets commits even then. Then its tracks' files and its art
  are deleted, and the folders left empty in the music area pruned. A file
  outside the music area, in the inbox, or that another album points at is
  never deleted, as in the cleanup. The album is reported as `removed`,
  naming any album it replaced: that one is gone already
  ([import-duplicates.md](import-duplicates.md)), and is not brought back.
  Beets' `finalize` is not run for it: with resuming and incremental imports
  forced off, it would only tell plugins that the album was imported.
- **A removal that fails** fails the import. If the rows cannot be removed,
  nothing is deleted. If a file cannot be deleted, the rest still are, and
  the failure names each file left in the music area. Either way the
  library never keeps an album whose files have been deleted.
- **Stop and restarts.** Stop keeps the album and ends the import, and so
  does shutting down. A restart during the review needs nothing: there is no
  record. This matches what killing `beet import` would leave.

## Tests

No test reaches MusicBrainz.

- **The fake metadata source.** `backend/tests/beets_plugins/fakesource.py`
  is a `MetadataSourcePlugin` offering the releases in `tests.seed.RELEASES`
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
400 `invalid_folder`, 404 `folder_not_found`, and 409 `import_running` or
`cleanup_pending`. `POST /api/import/answer` refuses with 409 `not_waiting`,
`album_not_current`, `revision_not_current`, `duplicate_action_required`,
`duplicate_action_not_needed`, `not_reviewing` (keep or remove while a
question waits) or `review_waiting` (a question's answer while a review
waits), 404 `candidate_not_found`, 400
`blank_search` or `invalid_release_id`, and 422 for a malformed answer.
Messages never include a host path.

## Consequences and limitations

- The import relies on Beets internals beyond the plugin surface: its
  pipeline stages, `ImportTask.add`, `lookup_candidates`,
  `manipulate_files`, `finalize` (skipped for a removed album),
  `Item.writable_media_fields`, `Album.item_keys`, `set_choice`, `find_duplicates` and
  `remove_duplicates`, `ImportSession.choose_match` and
  `get_duplicate_action`,
  `albums_in_dir`, and the listener registry. A Beets upgrade must be checked
  against the `test_api_import*.py` and `test_import_recovery*.py` tests.
- A release ID is read by `extract_release_id` with the name of each
  loaded source, not by the source's own `_extract_id`, which Beets keeps
  private. A future source that reads IDs its own way would need its name
  in Beets' patterns. Only `musicbrainz` is loaded today.
- A rescan does not group the inbox again: files moved to another folder
  are not found, and the album's folders are read as they were found.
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
