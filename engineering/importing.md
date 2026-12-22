# Importing

How beets-ui imports albums from the inbox into the library, and how it
cleans up an album an import left half-imported. Read this before changing
`importer.py`, `recovery.py` or `backup.py` in the library adapter
(`backend/src/beets_ui/library/`), or `POST` and `GET /api/import`. How
beets-ui uses Beets in general, and what it trusts Beets with, is in
[beets.md](beets.md).

## Running an import

`POST /api/import` imports a folder of the inbox, given relative to it, as
`beet import -A <folder>` would: every album Beets finds in it, with its
files' own tags. `importer.py` runs it as a Beets `ImportSession` on a
background thread and returns at once; `GET /api/import` reports it. One
import runs at a time.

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
  file. Nothing is written before the import starts.
- **The pipeline.** `_Session.run` builds Beets' pipeline for an import
  without autotagging or plugins, as `ImportSession.run` would: a reader,
  then Beets' own `import_asis` and `manipulate_files` stages (from
  `beets.importer.stages`, which Beets does not export). It runs on one
  thread, as Beets runs it with `threaded: no`, so each album goes through
  every stage before the next is read, and only one album is ever saving.
  Each album is added to the library and its files copied into the music
  area at the configured paths. No tags are written: Beets writes them only
  for a match or retag. Duplicates (an album with the same album artist and
  album in the library) are skipped: `get_duplicate_action` answers `SKIP`.
- **The reader is beets-ui's.** Beets' own reader
  (`ImportTaskFactory.read_item`) writes into the inbox for two kinds of
  file: it runs `ffprobe` on a file without an extension and writes a copy
  with one, and it writes the MP3 stream of a WAV file holding MP3 audio next
  to it and deletes the WAV. Both would change the inbox, fail on a
  read-only one, and `ffprobe` is not in the image. `_read_tasks` groups files
  into albums with Beets' own `albums_in_dir` and reads each with
  `Item.from_path`, which only reads, as listing the inbox will. Every file
  not imported is reported against its album with a reason: `no_extension`,
  `mp3_in_wav` (detected as Beets does, with mutagen), `not_audio`,
  `unreadable`, or `outside_inbox` (a link out of the inbox). Files in a
  folder with no importable audio belong to no album, and are reported on
  the import itself. Reported paths are relative to the inbox; bytes of a
  name that is not valid UTF-8 are escaped (`caf\xe9.jpg`), so the status
  is always valid JSON.
- **Results.** Each album reports its result when Beets finalizes it
  (`_AlbumTask.finalize`): imported, with its album ID and track count, or
  skipped as a duplicate. An exception from Beets fails the import, with a
  message that names its type (and an `OSError`'s reason) but no host path;
  the server log has it in full. The status lives in memory: after a restart
  there is no last import, unless the restart interrupted one.
- **Reads while importing.** The library keeps SQLite's default rollback
  journal. A writer blocks readers only while it commits; then a reader
  waits, for up to SQLite's 5 s timeout. The import's writes are short
  transactions (adding an album, storing a track's new path), so
  `GET /api/tracks` keeps working, and shows the new tracks once the import
  has finished. `test_api_import.py` reads throughout an import, and while
  another connection holds the write lock.

## Interrupted imports

Saving an album takes several steps in Beets 2.15. `import_asis` adds the
album and its tracks to the library, with paths still pointing at the inbox
originals. `manipulate_files` then copies each file into the music area,
storing each track's new path straight after its copy, and finally sends
`import_task_files`, whose handlers (`fetchart`'s `cover.jpg`, `embedart`,
`scrub`; no plugin is loaded yet) finish the album. A restart, a crash or a
failure anywhere in between leaves the album half-imported, and importing
it again finds it as a duplicate of the broken one. `beet import` has the
same gap.

The library alone cannot tell such an album apart: once its tracks point
into the music area it looks finished. Working out the copies' paths from
the path formats is not safe either: Beets adds a suffix when a path is
taken (`01 title.1.mp3`), so a worked-out path can be another album's file.
So beets-ui keeps its own record while each album saves.

- **The record** is `import-saving.json` in the config area
  ([data-locations.md](data-locations.md)). `_AlbumTask.add` writes it,
  naming the album's inbox folders, before Beets adds the album. In the same
  transaction as Beets' add, before it commits, it adds the album's ID,
  album artist and title. Beets commits a transaction even when an
  exception leaves it, so any failure in the add or in updating the record
  rolls the whole add back: the library never holds an album, or part of
  one, that the record does not name. Each copy's source and
  destination are added as Beets reports the copy finished (`item_copied`).
  `removed_album_ids` has room for albums the duplicate decision removes;
  there are none yet. The record is deleted when `manipulate_files` returns,
  after the last `import_task_files` handler. Each change writes
  `import-saving.json.new` and renames it over the record, so a stopped
  process leaves the old record or the new one, never half of one. Paths
  are stored as their bytes, in base64, because a name may not be valid
  UTF-8.
- **Hearing about copies.** Beets sends events only to the listeners in
  `BeetsPlugin.listeners`. Beets 2.15 annotates `register_listener` so that
  no function type-checks against it, so `importer.py` adds its listener to
  that registry directly. It is a listener, not a plugin: Beets' plugin
  loading stays off. It finds the album being saved through a context
  variable set on the import's thread.
- **Cleanup** (`clean_up_interrupted` in `recovery.py`) runs at startup,
  after the migration, and on the import's thread as soon as an import
  fails. With no record it does nothing, and takes no backup. Otherwise it
  backs the library up (`library.db.<time>.before-import-cleanup.bak`, as
  for a migration, by `backup.py`; a numbered name if one was taken in the
  same second). It then deletes the copies the record lists and the album's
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
  and why, and the folders that may hold a copy cut off half-way.
- **Failure is safe.** A failed cleanup is logged and reported; the app
  starts, and the record and any backup are kept. While the record exists,
  `POST /api/import` is refused with 409 `cleanup_pending`, because the
  album would be found as a duplicate. A restart tries again. A library that
  needs migrating is not cleaned up: Beets would migrate it on opening it
  for writing.
- **An unreadable record** (truncated by a disk error, say) would fail every
  restart the same way, so it is moved aside, to
  `import-saving.json.<time>.invalid`, and imports go on. The cleanup is
  reported as failed, naming that file: the album it named was not cleaned
  up, and may still be in the library. If it cannot be moved, imports stay
  refused until it is deleted by hand.

## API errors

`POST /api/import` reports the library's errors as `GET /api/tracks` does
([beets.md](beets.md#api-errors)). It also refuses with 503
`music_dir_not_configured`, `music_dir_not_found`, `music_dir_not_writable`,
`inbox_dir_not_configured`, `inbox_dir_not_found` or `library_not_writable`,
400 `invalid_folder`, 404 `folder_not_found`, and 409 `import_running` or
`cleanup_pending`. Messages never include a host path.

## Consequences and limitations

- The import relies on Beets internals beyond the plugin surface: its
  pipeline stages, `ImportTask.add`, `manipulate_files` and `finalize`,
  `albums_in_dir`, and the listener registry. A Beets upgrade must be checked
  against `test_api_import.py`.
- The import thread is a daemon thread: shutting down does not wait for it.
  An album it was saving is cleaned up at the next startup.
- A read waits for an import's commit for at most 5 s, then fails with
  `library_unreadable`. Commits that long are not expected at this size.
- The record survives a stopped process, not a power cut: the folder is not
  synced after the rename.
- Removing empty folders can remove an empty folder that was there before
  the import. A folder holding only clutter such as `.DS_Store` is kept.
- If the duplicate decision had removed an older album, its files would be
  gone. The backup holds its library rows only. Duplicates are skipped for
  now, so this cannot happen yet.
- Plugins are not supported yet.
