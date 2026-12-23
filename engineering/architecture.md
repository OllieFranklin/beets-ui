# Architecture

What the application is built from and how it runs in development. Read this
before changing the technology stack, the API layer, the development
environment, `compose.yaml`, or how instances are run side by side.

How beets-ui uses Beets is in [beets.md](beets.md), where it keeps its data
is in [data-locations.md](data-locations.md), and the production image is in
[production-image.md](production-image.md).

## Technology stack

beets-ui is a web frontend for Beets, a Python music library manager. It is
self-hosted and maintained mostly by coding agents, so the stack has to catch
defects mechanically and stay small.

- **Backend:** Python with FastAPI, Pydantic and uvicorn, and Beets as a
  library ([beets.md](beets.md)). uv manages dependencies and Python itself.
  Ruff formats and lints, basedpyright type-checks in `all` mode, and tests
  use pytest with Hypothesis.
- **Frontend:** Vue 3 (Composition API, `<script setup>`) with TypeScript and
  Vite, Vue Router with typed file-based routes, Tailwind CSS with a closed
  set of design tokens, TanStack Query for everything that comes from the
  API ([server-state.md](server-state.md)), TanStack Virtual for long
  lists, and Reka UI for accessible parts inside the kit, such as the tree
  ([frontend.md](frontend.md)). pnpm manages
  dependencies. ESLint (typescript-eslint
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
- Each library is added only when a feature needs it (constitution §7); the
  ones planned are in [docs/design/frontend.md](../docs/design/frontend.md).

Not used, and why:

- **TanStack Router.** It has a Vue adapter, but Vue is a minor platform for
  it. Vue Router 5 gives typed routes as Vue's own router.
- **Pinia, or any store.** Server state lives in TanStack Query, and the rest
  is local to a component or in the URL. A store would be a third place for
  state. State that should survive a reload, such as a filter, goes in the
  URL through the router's typed params.
- **A component library, `tailwind-merge`, `class-variance-authority` and
  `clsx`.** The kit is the component library
  ([frontend.md](frontend.md#the-kit)). `tailwind-merge` exists so that a
  caller can override a component's classes, which is exactly what the kit
  forbids. Variants are typed props instead.
- **shadcn-vue, installed.** Its components are built on Reka UI and
  Tailwind and are useful to read, but they bring the three packages above.
  Use it as reference code only.
- **Storybook or Histoire.** The kit page with its Playwright screenshots
  does the same job without another tool
  ([frontend.md](frontend.md#the-kit-page)).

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

## Development environment

Development uses separate containers: uvicorn with `--reload`, and the Vite
dev server with hot module replacement. Vite proxies `/api`, so development
also has a single origin.

Hot reload uses `docker compose watch` (file sync), not bind mounts. File
events from bind mounts are unreliable on Docker Desktop for Windows, and
avoiding bind mounts keeps host filesystem access out of the containers.

The dev backend reads a demo library from its config area, a volume of its
own ([Seeded libraries](#seeded-libraries)).

## Seeded libraries

`just dev` and `just test-e2e` each run on a small, known Beets library, so
real data can be seen and tested with no setup.

- **One definition.** `DEMO_TRACKS` in `backend/tests/seed.py` describes the
  demo library: a few albums, a non-ASCII title and a track with no album.
  `INBOX_FILES` there describes the demo inbox: albums of FLAC and MP3 files
  with tags, including a multi-disc album, non-ASCII names, a track with no
  year, and files Beets would write into the inbox to read (no extension, a
  WAV holding MP3). `tests/inbox_builder.py` generates them in code, the
  smallest streams `mediafile` reads, tagged with Beets' own API; no audio
  file is committed, and the tests generate the same files.
  It is built with `tests/library_builder.py`, the builder the tests use, so
  there is one way to build a library. Its schema is whatever the pinned
  Beets version writes ([beets.md](beets.md)); no database file is
  committed. `tests/test_seed.py` checks the library it builds, and
  `e2e/tests/api/library.spec.ts` checks the same tracks through the API.
- **The `seed` service** (profiles `dev` and `e2e`, `backend-dev` image)
  runs `python -m tests.seed /config` and exits. It writes `library.db`
  into the project's `seeded-config` volume only if there is none. Each run
  builds it in a staging directory of its own and renames it into place, so an
  interrupted or concurrent run (`just reseed` while `just dev` starts)
  leaves no partial library. The dev `backend` and `e2e-app` mount that volume as
  `/config` and start only after `seed` succeeds.
- **Development.** The library persists across `just dev` and `just stop`.
  `just reseed` replaces it with a fresh copy (`--replace`); the running
  backend sees it on the next request, since it opens the library per
  request. Nothing is written to the host filesystem. A fresh seed is current,
  so startup leaves it alone; after a Beets upgrade, a persisted dev library
  is migrated at the next start, with a backup beside it in the volume, like
  any other ([beets.md](beets.md#migration-on-startup)).
- **The demo inbox.** The `seed-inbox` service (profiles `dev` and `e2e`)
  runs `python -m tests.seed --inbox /inbox`, which fills the project's
  `seeded-inbox` volume if it is empty. The dev `backend` and `e2e-app`
  mount it read-only, so an import that wrote to it would fail.
- **Importing in development.** The dev `backend` imports into its own
  `dev-music` volume. `just reseed` also empties that volume, so a fresh
  library does not sit next to copies from earlier imports, which Beets would
  otherwise avoid by suffixing new paths (`01 Title.1.flac`). The inbox is
  never written, so it is kept.
- **End-to-end.** Each run's project has its own new `seeded-config` and
  `seeded-inbox` volumes, removed with the project afterwards, including on
  failure. `e2e-app` imports into the image's own `/music`.
  `e2e/tests/api/library.spec.ts` imports an album and finds its tracks.
  `e2e-app-mapped` runs the same image with `PUID` and `PGID`, on a copy of
  the library that `seed-mapped` gives to that user, importing into a new
  `mapped-music` volume. The `e2e` runner mounts both read-only, and
  `e2e/tests/api/user-mapping.spec.ts` checks who owns what the import wrote
  ([production-image.md](production-image.md#startup)).
  `e2e-app-new-narrow` and `e2e-app-new-wide` run the same image on a new
  install: new, empty config and music volumes, and no library.
  `e2e/tests/new-install.spec.ts` creates the library from the library
  screen, on the instance for its browser width, because creating one
  changes the server's state.
- **Never in production.** Seeding code lives under `backend/tests/`, and the
  `prod` image contains only `backend/src`, so it cannot seed; the app itself
  creates only an empty library, when asked, on a new install
  ([data-locations.md](data-locations.md)). The
  `prod` profile mounts the `config` volume, never `seeded-config`, so a dev
  library does not appear in `just prod`. This is enforced by the image
  contents and `compose.yaml`; no test checks it.

Consequences and limitations:

- The seeded library is written by root in the `backend-dev` image. The
  `seed` service then gives the `seeded-config` volume to `SEED_OWNER`, the
  `prod` image's user (uid 10001, `chown -R`), so `e2e-app` can write the
  library and its journal. That uid is repeated in `compose.yaml` and
  `Dockerfile`; `seed-mapped` repeats `e2e-app-mapped`'s `PUID` and `PGID`.
- `just dev` relies on `docker compose up --wait` accepting the exited
  `seed` container as a `service_completed_successfully` dependency.
  Compose v2.40.3 does; some Compose releases have made `--wait` fail on a
  container that exited 0. No Compose version is pinned, and CI does not run
  `just dev`, so a Compose that fails this is not caught.
- A run killed outright (not interrupted by an error) leaves a hidden
  `.seeding-*` directory in the volume. It is never read.
- A dev library left by an older Beets version is refused
  (`library_schema_mismatch`) after a Beets upgrade, until `just reseed`.
- The `seeded-config`, `seeded-inbox` and `dev-music` volumes outlive
  `just stop` and the worktree. Remove them with
  `docker volume rm <project>_seeded-config` (and likewise).
- The demo library's own tracks have no audio files; only imported ones do.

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
  services (`e2e-app`, `e2e-app-mapped` with PUID and PGID, and the two
  new-install instances) publish no
  ports, and they and the Playwright service share an internal network with no route out, so imports never reach
  MusicBrainz. `e2e-app` and `e2e-app-mapped` look albums up on
  `e2e-musicbrainz` instead (`BEETS_UI_MUSICBRAINZ_URL`), a stub on the same
  network, with no published port, that fails every lookup at once
  ([importing.md](importing.md#tests)). They wait for its health check. The recipe removes its
  containers, networks, images and volumes afterwards, including on failure.
- State lives only in the data areas ([data-locations.md](data-locations.md)).
  `just prod` mounts a host folder only when the checkout's own `.env` names
  it; otherwise each area is a volume namespaced by the project. Host paths
  are never implicit. The dev and end-to-end libraries are in a separate
  volume, also namespaced by the project
  ([Seeded libraries](#seeded-libraries)), so a library belongs to exactly
  one instance.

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
