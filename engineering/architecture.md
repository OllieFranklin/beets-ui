# Architecture

What the application is built from and how it runs. Read this before changing
the technology stack, the API layer, the Docker image, `compose.yaml`, or how
instances are run side by side.

## Technology stack

beets-ui is a web frontend for Beets, a Python music library manager. It is
self-hosted and maintained mostly by coding agents, so the stack has to catch
defects mechanically and stay small.

- **Backend:** Python with FastAPI, Pydantic and uvicorn. uv manages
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
- reducing the image size (about 320 MB, mostly the standalone Python runtime
  and Debian).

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
- `just` exports `COMPOSE_PROJECT_NAME`. It comes from `.env` when set, and
  otherwise is `beets-ui-` plus the first 8 hex digits of the SHA-256 of the
  checkout path. Separate checkouts are therefore isolated by default, and
  the name is stable across runs.
- Published host ports (`DEV_PORT`, `APP_PORT`) and the bind address
  (`BIND_ADDRESS`, default `127.0.0.1`) are configurable per instance.
  Container ports are fixed: 8000 for the backend and prod, 5173 for Vite.
- Only the entry point is published. The dev backend is reachable only on the
  project network, through Vite's proxy.
- `just test-e2e` runs in a fresh `beets-ui-e2e-<uuid>` project. Its app
  service (`e2e-app`) publishes no ports, and the recipe removes its
  containers, network and images afterwards, including on failure.
- There is no persistent state yet. Future Beets library or music mounts must
  be explicit per-instance configuration, never implicit host paths.

Consequences and limitations:

- Two checkouts can run `just dev` or `just prod` at once if their ports
  differ. A port clash fails loudly at startup.
- Plain `docker compose` commands (without `just`) fall back to the directory
  name as the project name, unless `COMPOSE_PROJECT_NAME` is set in `.env`.
