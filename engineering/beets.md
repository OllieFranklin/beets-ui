# Beets integration

How beets-ui reads a Beets library, and what it trusts Beets with. Read this
before changing the library adapter (`backend/src/beets_ui/library/`), the
Beets version or Beets configuration, or the errors `GET /api/tracks` returns.

beets-ui uses Beets (`beets==2.15.0`, pinned exactly) as a Python library, not
through its command line. Beets' Python API is not a stable public interface,
its item fields are typed `Any`, it keeps global configuration, and opening a
library can change its schema. Beets is therefore treated as an untrusted
dependency (constitution §1, §3, §4).

The boundary:

- `beets_ui.library` is the only package that imports `beets`, `mediafile` or
  `confuse`. The one exception is `backend/tests/library_builder.py`, which
  builds test libraries with Beets' own API. `tests/test_beets_boundary.py`
  fails, naming the file and line, on any other import.
- Its public interface (`open_library`, `Library.tracks`, `Track` and the
  `LibraryError` subclasses) uses only beets-ui's own types. No Beets type or
  exception, and no `Any`, crosses it.
- `beets_db.py` holds the Beets-facing code. Importing it replaces Beets'
  global configuration with Beets' built-in defaults, so `BEETSDIR` and
  configuration in the home directory are never read, and turns off backups
  before data migrations. Plugins are never loaded.

Trust rules:

- **Use the surfaces plugins use.** Beets has no formal public Python API.
  Its de facto stable surface is what third-party plugins depend on:
  `Library`, `Item`, `Album`, queries and config. The adapter reads through
  `Library.items()`, not raw SQL on Beets' tables, so that a Beets upgrade
  breaks as little as possible. The read-only connections (see below) are the
  one protected hook it overrides.
- **Opening never modifies or creates the file.** Before Beets sees the file,
  its schema is checked over a read-only SQLite connection, and the library is
  refused with `LibrarySchemaMismatchError` if Beets would change it on
  opening: a table, column (by name) or index that the pinned Beets version
  creates is missing, or one of its data migrations is unrecorded. It is also
  refused if it records a data migration the pinned version does not know,
  because a newer Beets wrote it. Beets then opens the file through SQLite
  connections in read-only mode, so a write attempt fails rather than
  changing the file.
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

`GET /api/tracks` opens the library database in the config area
([data-locations.md](data-locations.md)) and maps the outcome to responses: 503
`config_dir_not_configured`, 503 `config_dir_not_found`, 503
`library_not_found`, 503 `library_schema_mismatch`, 503 `library_unreadable`,
and 500 `invalid_library_data` with `item_id` and `field` (each null when
unknown). Messages never include a host path, which would reveal the host's
filesystem layout to API clients; the full error is logged on the server.

Verifying a Beets upgrade: bump the pin, run `just verify`, and read the
adapter's tests. They pin the behaviour relied on: opening leaves the file
byte-for-byte unchanged, libraries Beets would change are refused and others
accepted, values written by Beets' API read back unchanged (a Hypothesis
property test), Beets' normalisation of invalid stored values, and that
configuration in the environment has no effect. The expected schema comes
from the pinned Beets at runtime, so a Beets version that adds tables,
columns or migrations refuses existing libraries until they are migrated.
Migrating on startup, after an automatic backup, is planned (#22).

Consequences and limitations:

- A library last opened by an older Beets version is refused until it is
  migrated. Until #22, the user can open it once with `beet` of the pinned
  version.
- Bad stored values that Beets normalises are not reported, because the
  adapter validates Beets' view of the data rather than the bytes on disk.
- Each request opens and closes the library, and checks its schema. That is
  cheap at this size; revisit if it shows up in profiling.
- The schema check and the opening are two steps, so a file changed in
  between is caught only by the read-only connections.
- The boundary test reads `import` statements. It does not see
  `importlib.import_module` or `__import__` with a string.
- Plugins and beets-ui's own Beets config are not supported yet. The
  configuration isolation would become "loaded from beets-ui's own config
  file" rather than "built-in defaults only".
