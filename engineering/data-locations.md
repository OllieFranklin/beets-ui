# Data locations

Where beets-ui keeps its state, and how the image and `just prod` mount it.
Read this before changing `beets_ui.locations`, the data areas or their
variables, the `/config`, `/music` or `/inbox` mounts in `Dockerfile` or
`compose.yaml`, or `engineering/check-host-dirs.ts`.

beets-ui replaces the `beet` command line, so it owns its Beets state. It
keeps it in three areas, each configured separately, because they differ in
size and lifecycle: music is large and often on separate storage, the database
and config are small and backed up together, and an inbox is often a
downloads folder shared with other tools.

| Area   | Variable              | Image path | Holds                                                                                        |
| ------ | --------------------- | ---------- | -------------------------------------------------------------------------------------------- |
| config | `BEETS_UI_CONFIG_DIR` | `/config`  | the library database, `library.db`, and the import's record; reserved: the Beets config file |
| music  | `BEETS_UI_MUSIC_DIR`  | `/music`   | the music library: imports copy files into it                                                |
| inbox  | `BEETS_UI_INBOX_DIR`  | `/inbox`   | files waiting to be imported; never written                                                  |

- `beets_ui.locations` is the only definition of the variables, the areas and
  the database's file name. `main.py` reads them from the environment once;
  tests pass a `Locations` to `create_app` directly.
- **What is written.** Reading (`GET /api/tracks`) uses only the library
  database. An import (`POST /api/import`, [importing.md](importing.md))
  writes the library database, and copies files into the music area, in
  folders it creates there. While an album saves, it keeps a record of it
  next to the library, `import-saving.json`, written as
  `import-saving.json.new` and renamed; the record is gone once the album
  has saved. Cleaning up an album an import left half-imported
  ([importing.md](importing.md#interrupted-imports)) deletes the copies its
  record lists, and the folders in the music area it leaves empty. It only
  reads the inbox: no file in it is created, changed or deleted, which
  tests check byte for byte. Only
  `POST /api/import` validates the music and inbox areas. The Beets config
  file reserved in the config area is not read: beets-ui's Beets
  configuration is committed in the repo
  ([beets.md](beets.md#configuration)).
- **Backups.** Before migrating the library at startup, beets-ui writes a
  backup file next to `library.db` in the config area
  (`library.db.<time>.before-beets-<version>.bak`, see
  [beets.md](beets.md#migration-on-startup)), so the config area must be
  writable when a migration is needed. Before cleaning up a half-imported
  album it writes `library.db.<time>.before-import-cleanup.bak`. A name
  already taken in the same second gets a number
  (`...before-import-cleanup.2.bak`). An unreadable import record is moved
  aside, to `import-saving.json.<time>.invalid`. Backups and those files
  are not pruned.
- **Nothing is created.** Apart from those files, the import's record and
  the folders an import copies into, beets-ui never creates an area, a
  directory or an empty library, so a mistyped path cannot look like an
  empty library. Each
  failure has its own 503 error from `GET /api/tracks`:
  `config_dir_not_configured` (the variable is unset or empty),
  `config_dir_not_found` (the path does not exist, is not a directory, or
  cannot be listed) and `library_not_found` (no `library.db` in it).
  `POST /api/import` reports the same, and `music_dir_not_configured`,
  `music_dir_not_found`, `music_dir_not_writable`,
  `inbox_dir_not_configured`, `inbox_dir_not_found` and
  `library_not_writable`. `/api/health` does not depend on them. The folder
  is opened with `os.scandir` rather than checked with `Path.is_dir()`: a
  host folder the container's user cannot read still passes `is_dir()`, and
  the database inside it would then look missing.
- **In the image** the variables are fixed to `/config`, `/music` and
  `/inbox`, directories owned by the `beets-ui` user. The operator mounts a
  host folder or volume onto each (`-v /srv/beets-ui/config:/config`).
  The config and music folders must be writable; the inbox should be
  mounted read-only (`:ro`). Fixed
  container paths keep the absolute file paths Beets stores in its database
  valid whatever host folder is mounted. Without mounts the app starts, and
  `/api/tracks` reports `library_not_found`.
- They are not declared with `VOLUME`, which would give every container run
  without mounts three anonymous volumes that `docker compose down` (and so
  `just stop` and `just test-e2e`) leaves behind.
- **`just prod`** mounts each area from `CONFIG_HOST_DIR`, `MUSIC_HOST_DIR`
  and `INBOX_HOST_DIR` when set in the checkout's `.env` (or the
  environment), and otherwise from a named volume namespaced by the Compose
  project. The inbox is mounted read-only; config and music are writable.
  `just dev` and `e2e-app` mount none of these: they use a seeded demo
  library and a demo inbox, mounted read-only, from volumes of their own
  ([architecture.md](architecture.md#seeded-libraries)), so they never see
  the owner's library, and `just prod` never sees the demo one. The dev
  backend imports into a `dev-music` volume of its own; `e2e-app` into the
  image's own `/music`, discarded with the container.
- Docker creates a missing bind-mount source, as root, so a mistyped host
  folder would be mounted as a new empty folder. Compose's long syntax can
  refuse that (`create_host_path: false`) but cannot fall back to a named
  volume when the variable is unset. Instead `just prod` first runs
  `engineering/check-host-dirs.ts`, which reads `docker compose config` and
  fails, naming the folder, if a bind source is not an existing folder.

Consequences and limitations:

- The container runs as uid 10001, which must be able to read the host
  folders, and write the config and music folders. There is no PUID/PGID
  mapping yet. An import is refused if it cannot write the music folder,
  the config folder or the library.
- A library from a standalone `beet` install stores host paths, which do not
  match `/music`. Rewriting them is a later story.
- The named volumes `just prod` creates persist after `just stop` and after a
  worktree is removed; remove them with `docker volume rm`.
- Only `just prod` checks host folders. Plain `docker compose up` still lets
  Docker create a missing one.
