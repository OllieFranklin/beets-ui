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

- **Opening never modifies or creates the file.** Before Beets sees the file,
  its schema (tables, columns and declared types, indexes, and recorded data
  migrations) is compared with the schema the pinned Beets version gives a new
  library. Any difference, in either direction, is refused with
  `LibrarySchemaMismatchError`, which lists it. Beets would otherwise add
  tables or columns and run data migrations on opening. Beets then opens the
  file through SQLite connections in read-only mode, so a write attempt fails
  rather than changing the file.
- **Every value is validated.** Beets' own loader silently turns NULL, a blob,
  or text in a number column into a default value (`''` or `0.0`), and
  ignores a flexible attribute named like a fixed field. The adapter
  therefore validates the stored row with strict Pydantic models. The first
  invalid value raises `InvalidTrackError`, naming the item and the field, and
  no tracks are returned. Other flexible attributes are not read, so they are
  ignored.
- **Missing values.** Beets stores a missing text field as an empty string.
  The adapter returns it as `None`.

`GET /api/tracks` maps these errors to responses: 503 `library_not_configured`
when `BEETS_UI_LIBRARY` is unset, 503 `library_not_found`, 503
`library_schema_mismatch`, and 500 `invalid_library_data` with `item_id` and
`field`. `BEETS_UI_LIBRARY` is a stopgap until the configurable data folder.

Verifying a Beets upgrade: bump the pin, run `just verify`, and read the
adapter's tests. They pin the behaviour relied on: opening leaves the file
byte-for-byte unchanged, schema differences are refused, values written by
Beets' API read back unchanged (a Hypothesis property test), invalid stored
values are reported, and configuration in the environment has no effect. A
new Beets schema changes the expected schema automatically, so libraries
written by the previous version are refused until a migration story exists.

Consequences and limitations:

- A library written by any other Beets version is refused, including one
  that older versions upgraded over time and that still holds columns current
  Beets no longer defines (Beets never drops columns). Migrating, with a
  backup, is a later story.
- Tracks are read with plain SQL on the verified schema rather than through
  Beets' `Item`, because Beets' loader hides invalid data. Beets' query
  language is not used yet.
- Each request opens and closes the library, and compares its schema. That is
  cheap at this size; revisit if it shows up in profiling.
- The schema check and the opening are two steps, so a file changed in
  between is caught only by the read-only connections.
- The boundary test reads `import` statements. It does not see
  `importlib.import_module` or `__import__` with a string.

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
  Compose-only services.

Consequences and limitations:

- One artifact and one process, with no reverse-proxy configuration to
  maintain.
- uvicorn serves the static assets. That is adequate for a single-user
  self-hosted app, and an operator can put a reverse proxy in front.
- There is no SPA history fallback, because there is no client-side router.
  Unknown `/api/*` paths return JSON 404s, which a property test verifies.

Deferred until there is a requirement:

- the image release workflow, registry, versioning and multi-arch builds;
- the user-facing volume layout (`/config`, `/music`) and PUID/PGID user
  mapping;
- reducing the image size (about 440 MB, mostly the standalone Python runtime,
  Debian, and numpy, which Beets requires through `lap`).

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
- There is no persistent state yet. Future Beets library or music mounts must
  be explicit per-instance configuration, never implicit host paths.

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
