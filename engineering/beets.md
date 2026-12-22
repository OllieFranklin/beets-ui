# Beets integration

How beets-ui reads, migrates and imports into a Beets library, and what it
trusts Beets with. Read this before changing the library adapter
(`backend/src/beets_ui/library/`), the Beets version or Beets configuration,
or the errors `GET /api/tracks` and `/api/import` return.

beets-ui uses Beets (`beets==2.15.0`, pinned exactly) as a Python library, not
through its command line. Beets' Python API is not a stable public interface,
its item fields are typed `Any`, it keeps global configuration, and opening a
library can change its schema. Beets is therefore treated as an untrusted
dependency (constitution §1, §3, §4).

The boundary:

- `beets_ui.library` is the only package that imports `beets`, `mediafile`,
  `confuse` or `mutagen` (Beets' tagging library). The exceptions are two
  test helpers that use Beets' own API: `backend/tests/library_builder.py`
  builds test libraries and `backend/tests/inbox_builder.py` writes tagged
  audio files. `tests/test_beets_boundary.py` fails, naming the file and line,
  on any other import.
- Its public interface (`open_library`, `Library.tracks`, `Track`,
  `migrate_library`, `Importer` and its status models, and the
  `LibraryError` and `ImportRefusedError` subclasses) uses only beets-ui's
  own types. No Beets type or exception, and no `Any`, crosses it.
- `beets_db.py` holds the Beets-facing database code. Importing it sets
  Beets' global configuration to beets-ui's own
  ([Configuration](#configuration)). Plugins are never loaded.

Trust rules:

- **Use the surfaces plugins use.** Beets has no formal public Python API.
  Its de facto stable surface is what third-party plugins depend on:
  `Library`, `Item`, `Album`, queries and config. The adapter reads through
  `Library.items()`, not raw SQL on Beets' tables, so that a Beets upgrade
  breaks as little as possible. The read-only connections (see below) are the
  one protected hook it overrides.
- **Reading never modifies or creates the file.** Before Beets sees the file,
  its schema is checked over a read-only SQLite connection (`schema.py`), and
  the library is refused with `LibrarySchemaMismatchError` if Beets would
  change it on opening: a table, column (by name) or index that the pinned
  Beets version creates is missing, or one of its data migrations is
  unrecorded. It is refused with `LibraryNewerThanBeetsError` (a subclass) if
  it records a data migration the pinned version does not know, because a
  newer Beets wrote it. Beets then opens the file through SQLite connections
  in read-only mode, so a write attempt fails rather than changing the file.
  Only the startup step below lets Beets change an existing library.
- **What Beets leaves alone is accepted.** Extra columns, tables and indexes,
  and a different declared type on an existing column, are not refused.
  Libraries upgraded from older Beets versions have them, because Beets never
  drops a column and SQLite cannot change a declared type. (Libraries created
  by Beets 1.4.9, 1.6.0, 2.0.0 and 2.3.1 and then upgraded by 2.15 all have
  some.)
- **Values are validated as Beets returns them.** The fields of each `Item`
  are validated with strict Pydantic models. A value outside the model (such
  as a negative or infinite length), or a change in the type Beets returns,
  raises `InvalidTrackError`, naming the item and the field, and no tracks are
  returned. Values that Beets' loader normalises read as Beets interprets
  them: NULL or text in a number column becomes `''` or `0.0`, a blob becomes
  its `repr` string, and a flexible attribute named like a fixed field is
  ignored. Tests pin each of these, so a Beets upgrade that changes one is
  noticed.
- **Missing values.** Beets stores a missing text field as an empty string.
  The adapter returns it as `None`.

- **No Beets or SQLite exception escapes.** Any other database error (a lock
  held past SQLite's 5 s timeout, a corrupt file, a journal left by a crashed
  writer) becomes `LibraryUnreadableError`.

## Configuration

beets-ui owns its Beets configuration. `config.py` replaces Beets' global
configuration, before any Beets code reads it, with three layers, each
winning over the one before:

1. Beets' built-in defaults;
2. `backend/src/beets_ui/library/beets.yaml`, committed in the repo and built
   into the image, holding only settings beets-ui uses. It is taken from the
   owner's own Beets config: `import: {copy: yes, write: yes}`, and no
   `paths:` section, so Beets' default path formats apply
   (`$albumartist/$album%aunique{}/$track $title` and the others). Each
   story that adds a Beets feature or plugin adds its settings there;
3. `FORCED` in `config.py`: copy only (`copy` on; `move`, `link`,
   `hardlink`, `reflink` and `delete` off), no plugins, no autotagging,
   `remux_mp3_in_wav` off (see [Importing](#importing)), no resumed or
   incremental imports (their state file lives in Beets' own config folder),
   and no Beets backups before migrations.

`BEETSDIR`, the home directory and the config area are never read; no
settings page exists. The library database and the music folder never come
from the configuration: they come from `Locations`
([data-locations.md](data-locations.md)) and are given to each Beets
`Library` that beets-ui opens, because tests build several apps, with
different folders, in one process. `test_beets_isolation.py` shows that the
forced values and folders win over a file that sets them, while the file's
other settings apply, and that Beets config in `BEETSDIR` or the home
directory changes nothing.

## Importing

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
  folder), no import running, and the library's schema. Beets migrates a
  library it opens for writing, so a library that needs migrating is
  refused, as for reading; only startup migrates. The library is then opened
  in SQLite's read-write mode, which never creates a missing file. Nothing
  is written before the import starts.
- **The pipeline.** `_Session.run` builds Beets' pipeline for an import
  without autotagging or plugins, as `ImportSession.run` would: a reader,
  then Beets' own `import_asis` and `manipulate_files` stages (from
  `beets.importer.stages`, which Beets does not export). Each album is added
  to the library and its files copied into the music area at the configured
  paths. No tags are written: Beets writes them only for a match or retag.
  Duplicates (an album with the same album artist and album in the library)
  are skipped: `get_duplicate_action` answers `SKIP`.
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
  there is no last import.
- **Reads while importing.** The library keeps SQLite's default rollback
  journal. A writer blocks readers only while it commits; then a reader
  waits, for up to SQLite's 5 s timeout. The import's writes are short
  transactions (adding an album, storing its new paths), so `GET /api/tracks`
  keeps working, and shows the new tracks once the import has finished.
  `test_api_import.py` reads throughout an import, and while another
  connection holds the write lock.

## Migration on startup

beets-ui owns its library, so, like most self-hosted applications, it
migrates it at startup without asking. The migrations are Beets' own, not
beets-ui's, and some rewrite data heuristically (the multi-value genre
migration splits an old `genre` on `"; "`, `", "` and `" / "`), so a backup
always comes first.

- **When.** Starting the app (its FastAPI lifespan, `migrate_on_startup` in
  `main.py`) checks the library in the config area. If the pinned Beets would
  change it, `migrate_library` (`migration.py`) backs it up and then opens it
  with Beets for writing once, which creates missing tables, columns and
  indexes and runs unrecorded data migrations. It then checks the schema
  again, and fails if anything is still pending. A current library is not
  written to, and no backup is made. Nothing else migrates: reads stay
  read-only, and tests migrate only by starting the app (`with
TestClient(app)`). Building a _new_ library (the test builder, the seeded
  development library) is not migration.
- **The backup** is a file next to `library.db`, named with the UTC time and
  the Beets version migrated to, such as
  `library.db.2026-12-21T120000Z.before-beets-2.15.0.bak`. It is written with
  SQLite's backup API from a read-only connection, so it is consistent even
  with a journal present, and has the same contents as the original (not the
  same bytes: the API rewrites the header's change counter). It is created
  exclusively, so an existing file is never overwritten. Beets' own
  `create_backup_before_migrations` stays off: it runs only before data
  migrations, after columns and indexes have already been added, writes one
  file per migration, and skips empty tables. Backups are never pruned.
- **Forward only.** A library a newer Beets wrote is neither migrated nor
  read: `library_newer_than_beets`.
- **Migrations that depend on Beets config beets-ui does not give it.** Some
  Beets migrations read the music folder or the user's Beets config, which
  beets-ui does not pass to Beets yet. Each is decided explicitly:
  - `relative_path` makes stored paths relative to the music folder. Without
    one, Beets leaves absolute paths unchanged and still records the
    migration as done, so they would never be made relative. While it is
    pending and any `items/path` or `albums/artpath` is absolute (as Beets'
    migration decides, with `os.path.isabs`), nothing is backed up or
    migrated: `library_migration_unsupported`, naming the column. A later
    story that maps a `beet` library's paths to `/music` lifts this. With no
    absolute paths it runs.
  - `multi_genre_field` splits `genre` into `genres` on `"; "`, `", "` and
    `" / "`, and on a custom `lastgenre.separator` from the user's Beets
    config, which beets-ui does not read. It runs anyway, and the server log
    warns about it: a custom separator is rare, `lastgenre`'s default
    (`", "`) is covered, and the backup undoes it. Genres split on a custom
    separator stay one value, and `beet` would have split them.

  A Beets upgrade that adds a migration should be checked for the same
  dependence (see "Verifying a Beets upgrade").

- **Failures** leave the app running and `/api/health` unaffected.
  `GET /api/tracks` then reports the failure until the app restarts:
  `library_backup_failed` (nothing was changed; for example the config folder
  is read-only) or `library_migration_failed` (the library may be partly
  migrated; the message names the backup file). Any exception from Beets'
  migration code counts as a migration failure, and only its type reaches
  the API, since its message may name a host path; the server log has it in
  full. A missing config area or library, or an unreadable one, is not a
  startup failure: startup does nothing, and reading reports it as usual. An
  unexpected error before the backup is logged and also leaves the app
  running.
- **Restoring a backup.** Stop beets-ui, replace `library.db` in the config
  folder with the backup file (copy it, keeping the backup), and start a
  beets-ui whose Beets version matches the one the backup was taken before
  (or newer, to migrate again).

## API errors

`GET /api/tracks` and `POST /api/import` open the library database in the
config area ([data-locations.md](data-locations.md)) and map the outcome to
responses: 503
`config_dir_not_configured`, 503 `config_dir_not_found`, 503
`library_not_found`, 503 `library_schema_mismatch`, 503
`library_newer_than_beets`, 503 `library_migration_unsupported`, 503
`library_backup_failed`, 503
`library_migration_failed`, 503 `library_unreadable`, and 500
`invalid_library_data` with `item_id` and `field` (each null when unknown).
`POST /api/import` also refuses with 503 `music_dir_not_configured`,
`music_dir_not_found`, `music_dir_not_writable`, `inbox_dir_not_configured`,
`inbox_dir_not_found` or `library_not_writable`,
400 `invalid_folder`, 404 `folder_not_found` and 409 `import_running`.
Messages never include a host path, which would reveal the host's
filesystem layout to API clients; the full error is logged on the server.

Verifying a Beets upgrade: bump the pin, run `just verify`, and read the
adapter's tests. They pin the behaviour relied on: opening leaves the file
byte-for-byte unchanged, libraries Beets would change are refused and others
accepted, values written by Beets' API read back unchanged (a Hypothesis
property test), Beets' normalisation of invalid stored values, and that
configuration in the environment has no effect. The expected schema comes
from the pinned Beets at runtime, so a Beets version that adds tables,
columns or migrations has existing libraries migrated, after a backup, the
next time the app starts; the startup tests in `test_api_tracks.py` pin that.
Read each new data migration in Beets' `library/migrations.py`: if it
depends on the music folder or on Beets config, decide whether it runs, as
above, before bumping.

Consequences and limitations:

- The backup and the migration are two steps. Another process writing to
  the library between them would not be in the backup; beets-ui assumes it
  owns the library.
- A partly migrated library stays refused until it is restored from its
  backup, or the cause is fixed and the app restarted.
- Bad stored values that Beets normalises are not reported, because the
  adapter validates Beets' view of the data rather than the bytes on disk.
- Each request opens and closes the library, and checks its schema. That is
  cheap at this size; revisit if it shows up in profiling.
- The schema check and the opening are two steps, so a file changed in
  between is caught only by the read-only connections.
- The boundary test reads `import` statements. It does not see
  `importlib.import_module` or `__import__` with a string.
- **A restart during an import can leave an album half-imported.** Beets adds
  an album to the database before copying its files, and stores their new
  paths only after all of them are copied. Stopped in between, the library
  keeps an album whose tracks point at the inbox, or at partly copied files,
  and importing it again reports it as a duplicate. Remove it by hand for
  now; cleaning it up at startup is a later story
  ([docs/design/import.md](../docs/design/import.md#5-saving)). The import
  thread is a daemon thread: shutting down does not wait for it.
- A read waits for an import's commit for at most 5 s, then fails with
  `library_unreadable`. Commits that long are not expected at this size.
- The import relies on Beets internals beyond the plugin surface: its
  pipeline stages, `ImportTask.finalize` and `albums_in_dir`. A Beets upgrade
  must be checked against `test_api_import.py`.
- Plugins are not supported yet.
