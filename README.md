# beets-ui

A web frontend for [Beets](https://beets.io/), the music library manager.
Intended to run as a single self-hosted Docker container.

> Status: early. The app shows the backend's health and version, and the API
> lists the tracks of an existing Beets library (`GET /api/tracks`).

Where it is going: [ROADMAP.md](ROADMAP.md). Engineering policy:
[CONSTITUTION.md](CONSTITUTION.md). Agent instructions:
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
just dev     # backend + frontend with hot reload; prints the address
just ps      # this instance's containers and their addresses
just stop    # stop this instance's containers
just reseed  # fresh demo library, and no imported music
```

Ctrl+C stops watching for changes; the stack keeps running until `just stop`.

The development backend reads a small demo library, and can import the demo
inbox's albums (`POST /api/import`). Both are defined in
`backend/tests/seed.py` and seeded into this instance's own Docker volumes on
first start. They persist across restarts; `just reseed` restores the library
and removes imported music.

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
just prod   # run it detached, wait for healthy, print its address
just stop
```

The image serves the frontend and `/api` from one origin, runs the app as a
non-root user, and has a health check on `/api/health`.

### Data folders

beets-ui keeps its data in three places, each mounted separately, so that for
example the music can live on a NAS and the database on local disk:

| Container path | Holds                                       |
| -------------- | ------------------------------------------- |
| `/config`      | the Beets library database, `library.db`    |
| `/music`       | the music library, which imports copy into  |
| `/inbox`       | files waiting to be imported; never written |

```sh
docker run -p 8000:8000 \
  -e PUID="$(id -u)" -e PGID="$(id -g)" \
  -v /srv/beets-ui/config:/config \
  -v /mnt/nas/music:/music \
  -v ~/Downloads/music:/inbox:ro \
  <image>
```

On a new install, with no `library.db` in `/config`, the library screen
offers to create one. It refuses if the music folder already holds files
(other than hidden ones): then `/config` is more likely mounted in the wrong
place than new, and an empty library there would hide your real one. The app runs as the user
and group set by `PUID` and `PGID` (here, your own), which must be able to
read the host folders and write the config and music folders. Without them
it runs as uid and gid 10001. beets-ui never changes who owns your files,
with one exception: when `PUID` or `PGID` is set, an empty config or music
folder still owned by uid 10001, such as a new Docker volume, is given to
that user and group.

With `just prod`, set `CONFIG_HOST_DIR`, `MUSIC_HOST_DIR` and
`INBOX_HOST_DIR` in `.env` to mount host folders (the inbox read-only), and
`PUID` and `PGID` to the user and group that own them. `just prod` refuses to
start if a host folder does not exist, rather than letting Docker create it.
Each one left unset is a Docker volume belonging to this checkout, which
`just stop` keeps.

## Running multiple instances

Run one instance per checkout or git worktree (for example
`git worktree add` or `claude --worktree <name>`). Each gets its own Compose
project name (`beets-ui-<hash of path>`), so containers, networks and images
never collide. Unless `DEV_PORT` or `APP_PORT` is set, Docker publishes on a
free port, so instances do not clash on ports either. `just dev` and
`just prod` print the address, and `just ps` shows it later.

For a stable address to bookmark, set `DEV_PORT=5173` and `APP_PORT=8000` in
the `.env` of your main checkout. Worktrees do not get a copy of `.env`, so
they stay on Docker-chosen ports, which are in the ephemeral range and never
take yours. Two instances given the same fixed port fail at startup.

`just test-e2e` always uses a throwaway project with no published ports, so it
is safe to run while other instances are up.

## Configuration

Docker Compose reads instance settings from the environment or from this
checkout's own `.env` (see `.env.example`):

| Variable                                              | Default                           | Purpose                                                      |
| ----------------------------------------------------- | --------------------------------- | ------------------------------------------------------------ |
| `BIND_ADDRESS`                                        | `127.0.0.1`                       | host interface for published ports                           |
| `DEV_PORT`                                            | a free port chosen by Docker      | host port for `just dev`                                     |
| `APP_PORT`                                            | a free port chosen by Docker      | host port for `just prod`                                    |
| `CONFIG_HOST_DIR`, `MUSIC_HOST_DIR`, `INBOX_HOST_DIR` | this instance's own Docker volume | host folders for `just prod` ([data folders](#data-folders)) |

The Compose project name is always derived from the checkout path, and `just`
refuses to run if `COMPOSE_PROJECT_NAME` is set.

The application image reads `BEETS_UI_STATIC_DIR`, the directory of built
frontend assets, and `BEETS_UI_CONFIG_DIR`, `BEETS_UI_MUSIC_DIR` and
`BEETS_UI_INBOX_DIR`, the [data folders](#data-folders). The image sets all
four; mount folders rather than changing them.

It also reads `BEETS_UI_MUSICBRAINZ_URL`, the base URL of the MusicBrainz
server imports look albums up on, such as `https://musicbrainz.example.org`
or `http://192.168.1.20:5000` for a mirror. Unset or empty, it is
musicbrainz.org. A value that is not an `http` or `https` URL with a host,
or that has a malformed host or port, a path, a query, a fragment or
credentials, stops the app at
startup with a message naming the variable. The image does not set it, and
`just dev` and `just prod` do not pass it on.

## Troubleshooting

- **`just`, `pnpm` or `uv` not found:** mise is not activated in this shell.
  Activate it or use `mise exec -- just …`. In VS Code, restart the editor after
  installing mise.
- **`mise ERROR ... not trusted`:** run `mise trust` in the repository root.
- **`failed to connect to the docker API`:** start Docker Desktop.
- **`port is already allocated`:** another instance is using that port.
  Change or remove `DEV_PORT`/`APP_PORT` in `.env`.
- **`COMPOSE_PROJECT_NAME is derived from the checkout path`:** remove
  `COMPOSE_PROJECT_NAME` from `.env` and from the environment.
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
