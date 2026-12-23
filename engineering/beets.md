# Beets integration

How beets-ui reads, migrates and imports into a Beets library, and what it
trusts Beets with. Read this before changing the library adapter
(`backend/src/beets_ui/library/`), the Beets version or Beets configuration,
or the library errors `GET /api/tracks` and `POST /api/import` return.
Importing has its own document, [importing.md](importing.md).

beets-ui uses Beets (`beets==2.15.0`, pinned exactly) as a Python library, not
through its command line. Beets' Python API is not a stable public interface,
its item fields are typed `Any`, it keeps global configuration, and opening a
library can change its schema. Beets is therefore treated as an untrusted
dependency (constitution §1, §3, §4).

The boundary:

- `beets_ui.library` is the only package that imports `beets`, `mediafile`,
  `confuse` or `mutagen` (Beets' tagging library). The exceptions are test
  helpers that use Beets' own API: `backend/tests/library_builder.py` builds
  test libraries, `backend/tests/inbox_builder.py` writes and reads tagged
  audio files, and `backend/tests/fake_source.py` and
  `backend/tests/beets_plugins/` provide the fake metadata source
  ([importing.md](importing.md#tests)). `tests/test_beets_boundary.py`
  fails, naming the file and line, on any other import.
- Its public interface (`open_library`, `Library.tracks`,
  `migrate_library`, `create_library`, `Importer`, `configure` and
  `MusicBrainzServer` ([Configuration](#configuration)), `LibraryCreationError`,
  and the `LibraryError`, `LibraryCreationRefusedError`,
  `ImportRefusedError` and `ImportAnswerRefusedError` subclasses) uses only
  beets-ui's own types: the API's models in `beets_ui.models`
  ([backend.md](backend.md#module-layout)), such as `Track` and the import's
  status and answers. No Beets type or exception, and no `Any`, crosses it.
- `beets_db.py` holds the Beets-facing database code. Importing it sets
  Beets' global configuration to beets-ui's own
  ([Configuration](#configuration)). Plugins are loaded only when an import
  starts.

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
   owner's own Beets config: the `musicbrainz` plugin with genres,
   `import: {copy: yes, write: yes}`, and no `paths:` section, so Beets'
   default path formats apply (`$albumartist/$album%aunique{}/$track $title`
   and the others). Each story that adds a Beets feature or plugin adds its
   settings there;
3. `FORCED` in `config.py`: copy only (`copy` on; `move`, `link`,
   `hardlink`, `reflink` and `delete` off), plugins only from Beets' own
   package (`pluginpath` empty), `raise_on_error` on, so that a failed lookup
   can be reported, `remux_mp3_in_wav` off (see [importing.md](importing.md)),
   no resumed or incremental imports (their state file lives in Beets' own
   config folder), and no Beets backups before migrations;
4. the MusicBrainz server, if `BEETS_UI_MUSICBRAINZ_URL` names one.

**The MusicBrainz server** is the only Beets setting that comes from the
environment, and only through beets-ui's own variable. `main.py` reads it
with `MusicBrainzServer.from_environment` and calls `configure` again with it,
before the app is built and before any plugin is loaded (Beets' MusicBrainz
client reads its server once, when it is first used). A base URL such as
`http://e2e-musicbrainz:8080` becomes Beets' `musicbrainz.host`
(`e2e-musicbrainz:8080`, with the port) and `musicbrainz.https` (from the
scheme). Unset or empty, nothing is set, and Beets uses
`https://musicbrainz.org` at one request a second. A value that is not an
`http` or `https` URL with a host, or that has a path other than `/`, a
query, a fragment, credentials, a host that is not a host name or an IP
address, or a port outside 1 to 65535, raises `MusicBrainzURLError`,
naming the variable, so the app stops at startup: Beets would otherwise build
lookup URLs from it that never work. Only the form is checked: a well-formed
URL of the wrong server fails at the first lookup, reported on the album's
question. Beets' `ratelimit` for another server is left at its default, one
request a second. End-to-end runs point both importing apps at a stub that
fails every lookup at once ([importing.md](importing.md#tests)).

Nothing else of Beets' comes from the environment: `BEETSDIR`, the home
directory and the config area are never read; no settings page exists. The library database and the music folder never come
from the configuration: they come from `Locations`
([data-locations.md](data-locations.md)) and are given to each Beets
`Library` that beets-ui opens, because tests build several apps, with
different folders, in one process. `test_beets_isolation.py` shows that the
forced values and folders win over a file that sets them, while the file's
other settings apply, that Beets config in `BEETSDIR` or the home
directory changes nothing, and, starting the app as the image does, that
Beets' MusicBrainz client calls musicbrainz.org unless the variable names
another server, which then wins over the file's, and that a malformed value
stops the app. `test_musicbrainz_server.py` covers each kind of malformed
value.

## Importing

How imports run, and how an album an import left half-imported is cleaned
up, is in [importing.md](importing.md).

## Creating a library

`POST /api/library` creates an empty library on a new install; when it is
allowed is in [data-locations.md](data-locations.md).
`create_library` (`creation.py`) builds it:

- **Beets builds the schema.** A hidden, empty temporary file is created in
  the config area, and Beets opens it for writing once, which gives it the
  full schema of the pinned version and records its data migrations as done,
  as for any library Beets creates. The schema check (`schema.py`) then runs
  on it, and building fails if Beets would change anything on the next
  opening. So reading accepts the new library at once, and the next startup
  finds nothing to migrate and takes no backup. Building a library is not
  migration.
- **Never replaces a file.** The temporary file is then hard-linked as
  `library.db`. A link fails if the name exists, so a library is never
  overwritten, and of two requests at once exactly one succeeds; the other
  gets 409 `library_exists`. The temporary file, and any journal beside it,
  are removed either way, so a failure leaves no `library.db` and no
  temporary file.
- **Failures** are 500 `library_creation_failed`, with the reason and no
  path: SQLite's message, the operating system's `strerror`, or only the
  type of an exception from Beets' own code.

Limitations:

- A file system without hard links (some network shares, FAT) can't create
  a library; the request fails with `library_creation_failed` and leaves
  nothing behind. A rename can't be used instead: on Linux it replaces an
  existing file, and Python has no rename that refuses to.

## Migration on startup

beets-ui owns its library, so, like most self-hosted applications, it
migrates it at startup without asking. The migrations are Beets' own, not
beets-ui's, and some rewrite data heuristically (the multi-value genre
migration splits an old `genre` on `"; "`, `", "` and `" / "`), so a backup
always comes first.

- **When.** Starting the app (its FastAPI lifespan, `migrate_on_startup` in
  `startup.py`) checks the library in the config area. If the pinned Beets would
  change it, `migrate_library` (`migration.py`) backs it up and then opens it
  with Beets for writing once, which creates missing tables, columns and
  indexes and runs unrecorded data migrations. It then checks the schema
  again, and fails if anything is still pending. A current library is not
  written to, and no backup is made. Nothing else migrates: reads stay
  read-only, and tests migrate only by starting the app (`with
TestClient(app)`). Building a _new_ library (`POST /api/library`, the test
  builder, the seeded development library) is not migration.
- **The backup** is a file next to `library.db`, named with the UTC time and
  the Beets version migrated to, such as
  `library.db.2026-12-21T120000Z.before-beets-2.15.0.bak`. It is written with
  SQLite's backup API from a read-only connection, so it is consistent even
  with a journal present, and has the same contents as the original (not the
  same bytes: the API rewrites the header's change counter). It is created
  exclusively, so an existing file is never overwritten; a name already
  taken in the same second gets a number. `backup.py` writes
  it, as it does the backup before cleaning up a half-imported album
  ([importing.md](importing.md#interrupted-imports)), which runs after the
  migration. Beets' own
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
`POST /api/import`'s own refusals are in
[importing.md](importing.md#api-errors), and `POST /api/library`'s in
[data-locations.md](data-locations.md). Messages never include a host path, which would reveal the host's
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
- Only `musicbrainz` is loaded. Each plugin story checks its plugin against
  these rules.
