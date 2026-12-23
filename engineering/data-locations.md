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
  tests pass a `Locations` to `create_app` (`app.py`) directly.
- **What is written.** Reading (`GET /api/tracks`) uses only the library
  database. Creating a library (`POST /api/library`, below) writes
  `library.db`, built first as a hidden `.library.db.<random>.new` beside
  it, which is gone once it succeeds or fails. An import (`POST /api/import`, [importing.md](importing.md))
  writes the library database, and copies files into the music area, in
  folders it creates there. While an album saves, it keeps a record of it
  next to the library, `import-saving.json`, written as
  `import-saving.json.new` and renamed; the record is gone once the album
  has saved. Cleaning up an album an import left half-imported
  ([importing.md](importing.md#interrupted-imports)) deletes the copies its
  record lists, and the folders in the music area it leaves empty. It only
  reads the inbox: no file in it is created, changed or deleted, which
  tests check byte for byte. `POST /api/import` and `POST /api/library`
  validate the music area, and `POST /api/import` and `GET /api/inbox` the
  inbox area. The Beets config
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
- **Nothing is created** on its own. Apart from those files, the import's
  record and the folders an import copies into, beets-ui never creates an
  area or a directory, and creates a library only when asked, so a mistyped
  path cannot look like an empty library. Each
  failure has its own 503 error from `GET /api/tracks`:
  `config_dir_not_configured` (the variable is unset or empty),
  `config_dir_not_found` (the path does not exist, is not a directory, or
  cannot be listed) and `library_not_found` (no `library.db` in it).
  `POST /api/import` reports the same, and `music_dir_not_configured`,
  `music_dir_not_found`, `music_dir_not_writable`,
  `inbox_dir_not_configured`, `inbox_dir_not_found` and
  `library_not_writable`, all checked by `areas.py`. `/api/health` does not depend on them. The folder
  is opened with `os.scandir` rather than checked with `Path.is_dir()`: a
  host folder the container's user cannot read still passes `is_dir()`, and
  the database inside it would then look missing.
- **The one exception: creating a library on a new install.** A new install
  has no `library.db`, so the library screen offers to create one
  (`POST /api/library`). The app can't see host paths, so it can't ask the
  operator whether `/config` is the right folder; and a mistyped bind mount
  looks exactly like a new install, because Docker creates the missing host
  folder empty. So the guard comes from what the areas hold. The library is
  created only if the config area is configured, can be listed and written,
  and has no `library.db` (else 409 `library_exists`), and the music area is
  configured, can be listed and written, and holds no file at any depth
  other than hidden ones (names starting with `.`), else 409
  `music_dir_not_empty`. The music folder is the strongest signal: a new
  install has no music yet. If it has music but there is no library, the
  config mount is probably wrong (or the operator is switching from `beet`,
  a later story), and an empty library would hide the real one while
  imports went into it. Hidden files are ignored, because a NAS or a
  desktop leaves them in empty folders (`.DS_Store`, `.snapshot`); empty
  folders are ignored too. So are the folders a file system keeps at the
  root of a disk (`lost+found`, `$RECYCLE.BIN`, `System Volume
Information`), at the top of the music area only and without listing
  them: a new disk mounted as `/music` has one, and `lost+found` is often
  root's. NAS index folders such as `@eaDir` are not skipped: a NAS makes
  them only once there is media to index. Any other folder inside the music
  area that can't be listed counts as holding files. The other refusals are the codes above,
  plus 503 `config_dir_not_writable`; a failure while building is 500
  `library_creation_failed`. How the library is built:
  [beets.md](beets.md#creating-a-library).
- **In the image** the variables are fixed to `/config`, `/music` and
  `/inbox`, directories owned by the `beets-ui` user (uid and gid 10001).
  The operator mounts a host folder or volume onto each
  (`-v /srv/beets-ui/config:/config`).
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
- **Who owns them.** The app runs as the user and group set by `PUID` and
  `PGID`, uid and gid 10001 by default
  ([production-image.md](production-image.md#startup)), so an operator sets
  them to the owner of their host folders. That user must be able to read
  the areas, and write config and music; files it creates are its own. The
  entry point never changes the owner or permissions of anything inside an
  area. It gives only an area's own folder to that user, and only when the
  folder is empty and still owned by uid 10001: how Docker fills a new named
  volume from the image, so `just prod`'s default volumes work with `PUID`
  set. An empty host folder owned by uid 10001 is given away too, since it
  cannot be told apart from such a volume. Any other folder, such as one
  Docker created as root, keeps its owner. If the owner cannot be changed,
  the app starts anyway and reports a folder it cannot write. The
  inbox is only read, and the image's folder is readable by anyone, so it is
  never given away. `just prod` passes `PUID` and `PGID` on from `.env` or
  the environment.

Consequences and limitations:

- An import is refused if the app's user cannot write the music folder, the
  config folder or the library. beets-ui does not change the owner of
  existing files (no `chown -R`) or control the permissions of files it
  creates (no `UMASK`).
- A named volume that `just prod` created before `PUID` was set holds files
  owned by uid 10001, which a different `PUID` cannot write. Its owner must
  be changed by hand, or the volume removed.
- A library from a standalone `beet` install stores host paths, which do not
  match `/music`. Rewriting them is a later story.
- The named volumes `just prod` creates persist after `just stop` and after a
  worktree is removed; remove them with `docker volume rm`.
- Only `just prod` checks host folders. Plain `docker compose up` still lets
  Docker create a missing one.
- A container run with no mounts at all has empty `/config` and `/music`
  folders of its own, so it is offered, and allowed, to create a library
  there, which is lost with the container. Nothing tells a folder of the
  image from a mounted one yet.
- Two mistakes at once (a mistyped config mount and an empty or mistyped
  music mount that Docker created) still look like a new install.
