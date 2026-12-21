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

| Area   | Variable              | Image path | Holds                                                               |
| ------ | --------------------- | ---------- | ------------------------------------------------------------------- |
| config | `BEETS_UI_CONFIG_DIR` | `/config`  | the library database, `library.db`; reserved: the Beets config file |
| music  | `BEETS_UI_MUSIC_DIR`  | `/music`   | reserved: the music library                                         |
| inbox  | `BEETS_UI_INBOX_DIR`  | `/inbox`   | reserved: files waiting to be imported                              |

- `beets_ui.locations` is the only definition of the variables, the areas and
  the database's file name. `main.py` reads them from the environment once;
  tests pass a `Locations` to `create_app` directly.
- Only the library database is read today. A reserved area is neither used nor
  validated until a story needs it (constitution §7). The Beets config file is
  not read: Beets' configuration stays isolated
  ([beets.md](beets.md)).
- **Backups.** Before migrating the library at startup, beets-ui writes a
  backup file next to `library.db` in the config area
  (`library.db.<time>.before-beets-<version>.bak`, see
  [beets.md](beets.md#migration-on-startup)), so the config area must be
  writable when a migration is needed. Backups are not pruned.
- **Nothing is created.** Apart from those backups, beets-ui never creates
  an area, a directory or an empty library, so a mistyped path cannot look like an empty library. Each
  failure has its own 503 error from `GET /api/tracks`:
  `config_dir_not_configured` (the variable is unset or empty),
  `config_dir_not_found` (the path does not exist, is not a directory, or
  cannot be listed) and `library_not_found` (no `library.db` in it).
  `/api/health` does not depend on them. The folder is opened with
  `os.scandir` rather than checked with `Path.is_dir()`: a host folder the
  container's user cannot read still passes `is_dir()`, and the database
  inside it would then look missing.
- **In the image** the variables are fixed to `/config`, `/music` and
  `/inbox`, directories owned by the `beets-ui` user. The operator mounts a
  host folder or volume onto each (`-v /srv/beets-ui/config:/config`).
  Music and inbox can be mounted read-only (`:ro`) until a story writes to
  them. Fixed
  container paths keep the absolute file paths Beets stores in its database
  valid whatever host folder is mounted. Without mounts the app starts, and
  `/api/tracks` reports `library_not_found`.
- They are not declared with `VOLUME`, which would give every container run
  without mounts three anonymous volumes that `docker compose down` (and so
  `just stop` and `just test-e2e`) leaves behind.
- **`just prod`** mounts each area from `CONFIG_HOST_DIR`, `MUSIC_HOST_DIR`
  and `INBOX_HOST_DIR` when set in the checkout's `.env` (or the
  environment), and otherwise from a named volume namespaced by the Compose
  project. Music and inbox are mounted read-only. `just dev` and `e2e-app`
  mount none of these: they read a seeded demo library from a volume of
  their own ([architecture.md](architecture.md#seeded-libraries)), so they
  never see the owner's library, and `just prod` never sees the demo one.
- Docker creates a missing bind-mount source, as root, so a mistyped host
  folder would be mounted as a new empty folder. Compose's long syntax can
  refuse that (`create_host_path: false`) but cannot fall back to a named
  volume when the variable is unset. Instead `just prod` first runs
  `engineering/check-host-dirs.ts`, which reads `docker compose config` and
  fails, naming the folder, if a bind source is not an existing folder.

Consequences and limitations:

- The container runs as uid 10001, which must be able to read (and, once
  stories write, write) the host folders. There is no PUID/PGID mapping yet.
- A library from a standalone `beet` install stores host paths, which do not
  match `/music`. Rewriting them is a later story.
- The named volumes `just prod` creates persist after `just stop` and after a
  worktree is removed; remove them with `docker volume rm`.
- Only `just prod` checks host folders. Plain `docker compose up` still lets
  Docker create a missing one.
