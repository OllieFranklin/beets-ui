# beets-ui

A web frontend for [Beets](https://beets.io/), the music library manager.
Intended to run as a single self-hosted Docker container.

> Status: bootstrap skeleton. The app shows the backend's health and version;
> there is no Beets integration yet.

Engineering policy: [CONSTITUTION.md](CONSTITUTION.md). Agent instructions:
[AGENTS.md](AGENTS.md). Engineering documentation:
[engineering/README.md](engineering/README.md).

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with Compose v2.22 or later
  (Docker Desktop on Windows and macOS).
- [mise](https://mise.jdx.dev/getting-started.html). On Windows, run
  `winget install jdx.mise`, then
  [activate it](https://mise.jdx.dev/getting-started.html#activate-mise) in your
  shell or add `%LOCALAPPDATA%\mise\shims` to `PATH`.

mise installs every other tool at its pinned version (Node, pnpm, uv, just).
uv installs Python.

## Setup

```sh
git clone https://github.com/OllieFranklin/beets-ui.git
cd beets-ui
mise trust && mise install
just setup
```

Optionally, `cp .env.example .env` and adjust the values (see
[Configuration](#configuration)).

## Development

```sh
just dev    # backend + frontend with hot reload, http://localhost:5173
just stop   # stop this instance's containers
```

Edits under `backend/src` and `frontend/src` are synced into the containers and
reloaded. Changes to dependencies or configuration trigger a rebuild.

## Verification

```sh
just check    # fast: lint, type check, unit/component/property tests, API contract
just verify   # full, identical to CI: check + formatting + audit + image build + e2e
just format   # apply formatting
just gen-api  # regenerate openapi.json and frontend/src/api/schema.d.ts
```

Run `just` to list all recipes.

## Production image

```sh
just build  # build the image (named <project>-app)
just prod   # run it detached on http://127.0.0.1:${APP_PORT:-8000}, wait for healthy
just stop
```

The image serves the frontend and `/api` from one origin, runs as a non-root
user, and has a health check on `/api/health`.

## Running multiple instances

Each checkout gets its own Compose project name (`beets-ui-<hash of path>`), so
containers, networks and images never collide. Give each instance different
host ports. For example, to run two production instances from one checkout:

```sh
COMPOSE_PROJECT_NAME=beets-ui-a APP_PORT=8101 just prod
COMPOSE_PROJECT_NAME=beets-ui-b APP_PORT=8102 just prod
COMPOSE_PROJECT_NAME=beets-ui-a just stop   # instance b keeps running
```

In PowerShell, set the variables first, for example
`$env:COMPOSE_PROJECT_NAME="beets-ui-a"; $env:APP_PORT="8101"; just prod`.
For a long-lived checkout, put the values in its `.env`.

`just test-e2e` always uses a throwaway project with no published ports, so it
is safe to run while other instances are up.

## Configuration

Instance settings are read from the environment or `.env` (see `.env.example`):

| Variable               | Default           | Purpose                                        |
| ---------------------- | ----------------- | ---------------------------------------------- |
| `COMPOSE_PROJECT_NAME` | derived from path | namespaces all Docker resources of an instance |
| `BIND_ADDRESS`         | `127.0.0.1`       | host interface for published ports             |
| `DEV_PORT`             | `5173`            | host port for `just dev`                       |
| `APP_PORT`             | `8000`            | host port for `just prod`                      |

The application image reads one variable, `BEETS_UI_STATIC_DIR` (set inside the
image), which is the directory of built frontend assets.

## Troubleshooting

- **`just`, `pnpm` or `uv` not found:** mise is not activated in this shell.
  Activate it or use `mise exec -- just …`. In VS Code, restart the editor after
  installing mise.
- **`mise ERROR ... not trusted`:** run `mise trust` in the repository root.
- **`failed to connect to the docker API`:** start Docker Desktop.
- **`port is already allocated`:** another instance is using that port. Set
  `DEV_PORT`/`APP_PORT` in `.env`.
- **`ERR_PNPM_..._MINIMUM_RELEASE_AGE` or uv `exclude-newer` resolution
  errors:** the version you asked for is less than 7 days old. See
  [engineering/dependency-policy.md](engineering/dependency-policy.md).
- **`ERR_PNPM_IGNORED_BUILDS`:** a dependency wants to run an install script.
  Install scripts must be approved under `allowBuilds` (a protected policy
  change).
- **`just check-api` fails:** the backend API changed. Run `just gen-api` and
  commit the result.
- **Playwright "Executable doesn't exist":** the Playwright image tag in
  `Dockerfile` does not match `@playwright/test` in `pnpm-lock.yaml`.
