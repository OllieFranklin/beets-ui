# Architecture

What the application is built from and how it runs. Read this before changing
the technology stack, the API layer, the Docker image, `compose.yaml`, or how
instances are run side by side.

## Technology stack

beets-ui is a web frontend for Beets, a Python music library manager. It is
self-hosted and maintained mostly by coding agents, so the stack has to catch
defects mechanically and stay small.

- **Backend:** Python with FastAPI, Pydantic and uvicorn, and Beets as a
  library ([Beets integration](#beets-integration)). uv manages
  dependencies and Python itself. Ruff formats and lints, basedpyright
  type-checks in `all` mode, and tests use pytest with Hypothesis.
- **Frontend:** Vue 3 (Composition API, `<script setup>`) with TypeScript and
  Vite. pnpm manages dependencies. ESLint (typescript-eslint
  `strictTypeChecked` plus eslint-plugin-vue) lints, vue-tsc type-checks,
  Prettier formats, and tests use Vitest with @vue/test-utils, jsdom and
  fast-check.
- **API client:** generated types and `openapi-fetch` (see
  [API contract](#api-contract)).
- **Cross-cutting:** Playwright for browser acceptance tests, Docker Compose,
  just, mise ([toolchain.md](toolchain.md)), GitHub Actions and Dependabot.

Versions are pinned in [toolchain.md](toolchain.md#version-pinning) and the
lockfiles. TypeScript is held back; see
[dependency-policy.md](dependency-policy.md#exceptions).

Why:

- Python on the backend gives direct access to Beets as a library.
- The strictest available type checkers on both sides make agent-written code
  fail early. The rules are in [lint-rules.md](lint-rules.md).
- There is no router, state library, component library or CSS framework.
  Each is added only when a feature needs it (constitution §7).

Starlette's `TestClient` requires `httpx2`, not `httpx`, as a development
dependency.

## API contract

Hand-maintained Python and TypeScript models drift apart, so the backend's
Pydantic models are the only definition of the API.

- `beets-ui-openapi write` exports FastAPI's OpenAPI schema to `openapi.json`
  at the repository root. The output is deterministic: keys are sorted and
  line endings are LF.
- `openapi-typescript` generates `frontend/src/api/schema.d.ts` from it.
- Both files are committed. `just gen-api` regenerates them, and
  `just check-api` fails if either is stale, using the tools' own check modes.
  The check never modifies the working tree.
- The frontend calls the API through `openapi-fetch`, a client of about 6 kB
  typed by the generated `paths`. There is no custom API layer.

Consequences and limitations:

- A backend change that alters the API fails CI until the contract and types
  are regenerated. That makes contract changes visible in review.
- Responses are not validated at runtime in the browser. The backend is
  same-origin and generated from the same contract, so its types are trusted.
  Add runtime validation if an untrusted boundary appears.
- `openapi-typescript` needs a widened TypeScript peer range
  ([dependency-policy.md](dependency-policy.md#exceptions)). `check-api`
  verifies its output.

## Beets integration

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
([Data locations](#data-locations)) and maps the outcome to responses: 503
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

## Data locations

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
  ([Beets integration](#beets-integration)).
- **Nothing is created.** beets-ui never creates an area, a directory or an
  empty library, so a mistyped path cannot look like an empty library. Each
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
  project. Music and inbox are mounted read-only. `e2e-app` mounts none, so
  end-to-end runs never see the owner's library.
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

## Production image

beets-ui is distributed as a Docker image that users run themselves. The
frontend and API share one origin, so no CORS configuration is needed and no
backend port is exposed separately.

- One image: the `prod` target in `Dockerfile`. FastAPI serves the built Vite
  assets with `StaticFiles` alongside `/api`.
- It runs as the non-root user `beets-ui` (uid 10001) and has a `HEALTHCHECK`
  on `/api/health`. Uvicorn runs as PID 1 in exec form, so SIGTERM triggers a
  graceful shutdown.
- It is configured by environment variables only, and depends on no
  Compose-only services. Its data lives in mounted folders
  ([Data locations](#data-locations)).

Consequences and limitations:

- One artifact and one process, with no reverse-proxy configuration to
  maintain.
- uvicorn serves the static assets. That is adequate for a single-user
  self-hosted app, and an operator can put a reverse proxy in front.
- There is no SPA history fallback, because there is no client-side router.
  Unknown `/api/*` paths return JSON 404s, which a property test verifies.

Deferred until there is a requirement:

- the image release workflow, registry, versioning and multi-arch builds;
- PUID/PGID user mapping.

### Image size

The image is 249 MB uncompressed and 80 MB compressed (measured 2026-12-21,
x86-64). It was 336 MB and 105 MB before the removals below. The main
contributors are the virtualenv (95 MB, of which numpy and `numpy.libs` are
52 MB), Debian `trixie-slim` (88 MB) and the standalone Python runtime
(67 MB).

The `prod-runtime` stage removes what the running app never uses, before
`prod` copies `/opt/python` and `/opt/venv`. The development and e2e images
are unaffected. Each removal saves:

| Removed                                                                                                                                                                       | Uncompressed | Compressed |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------ | ---------- |
| From the standalone Python: pip, `ensurepip`, Tcl/Tk with `tkinter` and `_tkinter`, `idlelib`, `turtle`, `turtledemo`, `include/` (C headers), `share/` (man pages, terminfo) | 43.7 MB      | 12.5 MB    |
| `libpython3.15.so` and `libpython3.so`: the interpreter has libpython linked in statically, and no installed extension module links the shared library                        | 24.2 MB      | 7.5 MB     |
| `tests` directories of installed dependencies (numpy, `lap`, certifi)                                                                                                         | 18.8 MB      | 5.5 MB     |

Kept, on purpose:

- **Bytecode.** The precompiled `.pyc` files (35 MB, 11 MB compressed) stay.
  Without them, because the image sets `PYTHONDONTWRITEBYTECODE=1`, every
  start compiles in memory: importing the app took a median of 1.07 s instead
  of 0.29 s, and a container took 1.6 s instead of 0.7 s to answer
  `/api/health`.
- **numpy.** Beets requires it through `lap`, and the importer will need it.
  beets-ui does not import it today, but excluding it would leave the image
  inconsistent with the lockfile.
- **Debug symbols.** The Python that uv installs already has no debug
  sections; of the dependencies, only the `yaml` and `lap` extension modules
  carry some (about 3 MB). Stripping every shared library would save about
  10 MB, but it needs binutils in a build stage, and `strip` can corrupt the
  patchelf-modified libraries that wheels ship (such as numpy's OpenBLAS).
- **The base image.** A distroless base would save about 60 MB but leaves no
  shell for debugging and changes what Dependabot tracks.

To measure the image, build it under a fixed tag and read its sizes and
contributors:

```sh
docker build --target prod -t beets-ui:size .
docker image inspect beets-ui:size --format '{{.Size}}'                       # compressed bytes
docker run --rm --user root --entrypoint du beets-ui:size -sx --block-size=1 /  # uncompressed bytes
docker history beets-ui:size                                                  # uncompressed size of each layer
docker run --rm --entrypoint du beets-ui:size -s --si /opt/python /opt/venv /opt/beets-ui/static
```

`docker image inspect` reports the compressed size only with Docker's
containerd image store, the default in Docker Desktop. With the classic store
it reports the uncompressed size. With the containerd store, the SIZE that
`docker image ls` shows is the unpacked layers plus the compressed blobs
(441 MB before these removals), so do not compare it with either figure.

## Development environment

Development uses separate containers: uvicorn with `--reload`, and the Vite
dev server with hot module replacement. Vite proxies `/api`, so development
also has a single origin.

Hot reload uses `docker compose watch` (file sync), not bind mounts. File
events from bind mounts are unreliable on Docker Desktop for Windows, and
avoiding bind mounts keeps host filesystem access out of the containers.

## Instance isolation

Several instances must be able to run on one host at once (different
checkouts, branches or agents), and verification must not conflict with a
running instance.

- Every Docker resource is namespaced by the Compose project name. There are
  no `container_name`s, fixed network or volume names, or global image tags.
  Images are named `<project>-<service>`.
- `just` exports `COMPOSE_PROJECT_NAME` as `beets-ui-` plus the first 8 hex
  digits of the SHA-256 of the checkout path. Every checkout and git worktree
  is therefore isolated, and the name is stable across runs. It cannot be
  overridden: `just` refuses to run when `COMPOSE_PROJECT_NAME` is set,
  because an override copied between checkouts (for example in `.env`) would
  merge their instances, and silently ignoring it would hide that.
- Unless `DEV_PORT` or `APP_PORT` is set, Docker publishes the entry point on
  a free host port, so instances never clash on ports. `just dev` and
  `just prod` print the address after start-up, and `just ps` lists it. A
  fixed port is opt-in, for a stable address: the owner sets one in the main
  checkout's `.env`, which worktrees never get, and Docker's chosen ports are
  in the ephemeral range, so they cannot take it. The bind address is
  `BIND_ADDRESS` (default `127.0.0.1`). Container ports are fixed: 8000 for
  the backend and prod, 5173 for Vite.
- `.env` is per checkout. Docker Compose reads it from the checkout's own
  folder. `just` does not load it, because just's dotenv loading also searches
  parent folders, so a worktree under `.claude/worktrees/` would pick up the
  main checkout's fixed ports (`dotenv-path` falls back to parents too). It is
  not copied into Claude Code worktrees (`.worktreeinclude`) for the same
  reason. `just` only reads it to refuse `COMPOSE_PROJECT_NAME`.
- Only the entry point is published. The dev backend is reachable only on the
  project network, through Vite's proxy.
- `just test-e2e` runs in a fresh `beets-ui-e2e-<uuid>` project. Its app
  service (`e2e-app`) publishes no ports, and the recipe removes its
  containers, network and images afterwards, including on failure.
- State lives only in the data areas ([Data locations](#data-locations)).
  `just prod` mounts a host folder only when the checkout's own `.env` names
  it; otherwise each area is a volume namespaced by the project. Host paths
  are never implicit.

Consequences and limitations:

- Any number of checkouts and worktrees can run `just dev` or `just prod` at
  once. Two instances given the same fixed port fail loudly at startup.
- Without a fixed port the address changes each time the container is
  recreated: on every `just dev` or `just prod`, and when `just dev` rebuilds
  the frontend after a dependency or Vite config change. `just ps` shows the
  current address.
- `just dev` starts the stack detached and then watches, so Ctrl+C stops
  watching but leaves the stack running until `just stop`.
- Plain `docker compose` commands (without `just`) use the directory name as
  the project name, so they do not see the instance `just` started. Use the
  `just` recipes, or pass `--project-name` with the name from
  `just --evaluate COMPOSE_PROJECT_NAME`.
