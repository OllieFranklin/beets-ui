# Toolchain and verification

How tool versions are pinned and how the gate and CI run. Read this before
changing a tool version, a `just` recipe or the CI workflow. The commands
themselves are listed in [AGENTS.md](../AGENTS.md#commands) and defined in
`justfile`.

## Version pinning

The same exact versions of Node, pnpm, uv, just and Python are needed on
developer machines (Windows included), in CI and in Docker builds. Pinning
each tool separately (`.nvmrc`, `packageManager`, setup actions with version
inputs, Dockerfile `ARG`s) would copy each version into several files, and
the copies would drift.

- `mise.toml` pins node, pnpm, uv and just. `package.json`'s `engines`
  repeats the Node and pnpm versions, because pnpm enforces them from there
  (below); `just check` fails until both name the same versions
  ([the drift check](agent-instructions.md#the-drift-check)).
- `backend/.python-version` pins Python, which uv installs.
- Developers run `mise install`. CI uses `jdx/mise-action`. Docker build
  stages copy the mise binary from a digest-pinned `jdxcode/mise` image and
  install the tools from the same `mise.toml`.
- uv enforces its version range (`required-version` in
  `backend/pyproject.toml`). pnpm enforces Node and pnpm through `engines`
  with `engineStrict`.

Consequences and limitations:

- Changing a tool version touches `mise.toml`, and `package.json` too for
  Node or pnpm. mise itself is pinned in two places, the `jdxcode/mise`
  image in `Dockerfile` and the mise-action `version` in
  `.github/workflows/ci.yml`. Locally, any mise at or above `min_version` in
  `mise.toml` works.
- mise is part of the trust chain. It verifies the checksums of the tools it
  downloads.
- uv's `required-version` is a minor-version range, not the exact version.
  Dependabot runs its own bundled uv, and an exact pin would make every Python
  update job fail. A uv run outside mise is therefore only checked to the
  minor version. When Dependabot's uv moves to a new minor version, its update
  jobs fail until the range is moved with it.
- The Playwright image tag is pinned separately, because it must match
  `@playwright/test` ([dependency-policy.md](dependency-policy.md#upgrading)).

## Shells

On Windows, `just` runs recipes in PowerShell, because `sh` is not reliably on
the `PATH` there. Recipes are kept to one tool invocation per line so that they
behave the same in both shells. Only `test-e2e` and `update-screenshots` need
per-OS variants.

## Instance recipes

`dev`, `prod`, `ps`, `stop` and `reseed` act on this checkout's own Compose
project ([architecture.md](architecture.md#instance-isolation)). `reseed`
replaces the development library with a fresh demo library and empties the
development music volume
([architecture.md](architecture.md#seeded-libraries)). It is the only recipe
that deletes data, and only those volumes' contents. `stop` keeps volumes.

## The gate

- `just check` is the fast gate for use while working: everything that runs
  on the host without Docker or the network.
- `just verify` is the one authoritative gate before merging: `check`, plus
  the formatting check and the checks that need the network, the production
  image or a browser. The
  recipes in `justfile` say what each runs.
- `just test-image` runs `node --test` on the host against this checkout's
  image, because its tests start, stop and inspect containers, which
  Playwright inside Compose cannot. It uses only Node's built-in test
  runner. Its containers and volumes carry a label unique to the run and are
  removed afterwards.
- Verification never modifies files. Only `just format`, `just gen-api` and
  `just update-screenshots` ([frontend.md](frontend.md#screenshots)) write
  files.
- Checks run natively on the host through uv and pnpm. The dev servers and
  Playwright run in Docker.
- There are no coverage or mutation-score thresholds yet.

### Parallel recipes

`check`, `verify` and `typecheck` carry just's `[parallel]` attribute, so
each runs its dependencies at the same time. `verify` runs `check`'s recipes
and the Docker recipes (`build`, `test-image`, `test-e2e`) side by side.
Measured, pytest takes about half as long again while the image builds,
but the gate takes about as long as `test-e2e` and the build before it,
the slowest chain. Running `check` before the Docker recipes would add its
own time to that. `test-image` still waits for `build`, which runs once.
`typecheck` runs one recipe per type checker; together they take about as
long as basedpyright alone.
The checks are safe to overlap because none writes a file another reads:
only `vue-tsc` writes, its build info under `frontend/node_modules/.tmp`.

- A failed recipe makes the whole command exit non-zero, and just names it
  (``error: recipe `lint` failed``). just reports it once every other
  running recipe has finished, so `test-e2e` still removes its project.
- The recipes' output interleaves. Look for the recipe just names, or run
  it alone.
- `format`, `gen-api` and `update-screenshots` stay sequential: they write
  files.
- A machine with fewer cores gains less.

### Parallel backend tests

pytest runs in worker processes with pytest-xdist, turned on in
`[tool.pytest.ini_options]` (which says how many and why), so `just test`
and a plain `pytest` both run in parallel. Each worker is its own process, with its own Beets
configuration. Tests write only to their own temporary folders. A test that
fails only in parallel is an isolation bug: fix it, never serialise it.

Tests wait 0.1 s, not the app's 5 s, for another connection's lock on a
library: `conftest.py` sets Beets' `timeout`, which beets-ui's own
connections also use (`lock_timeout` in `library/config.py`). A test that
holds a lock the app must outwait uses the `long_lock_waits` fixture.

## CI

`.github/workflows/ci.yml` runs `just setup` and then `just verify` on Ubuntu,
with read-only `contents` permission, actions pinned by commit SHA and no
`continue-on-error`.

Because CI is exactly `just verify`, a green local `verify` predicts a green
CI run, apart from the network-dependent audit
([dependency-policy.md](dependency-policy.md#limitations)).

### CI layer cache

The runner's Docker starts empty, so without a cache every run would build
every image stage from scratch. BuildKit keeps its layers in the GitHub
Actions cache (`type=gha`) instead:

- `compose.ci.yaml` adds `cache_from` and `cache_to` to each service
  `just verify` builds. CI selects it with `COMPOSE_FILE`, set on the
  `Verify` step only. The recipes are unchanged, and locally, where
  BuildKit's own cache persists, the file is never used.
- There is one cache scope per build target (`prod`, `backend-dev`, `e2e`),
  because a build that writes a scope replaces what it held. One service
  per target writes its scope; the others only read it. `mode=max` keeps
  every stage, not only the last, so a change to one lockfile rebuilds only
  the stages after the layer that copies it.
- The gha backend needs a `docker-container` builder, which
  `docker/setup-buildx-action` creates and makes the default, and the cache
  service's URL and token (`ACTIONS_RESULTS_URL`, `ACTIONS_RUNTIME_TOKEN`),
  which GitHub gives only to actions. An `actions/github-script` step
  exports those two to later steps, after `just setup`.
- BuildKit keys each layer on its inputs' content, so a stale layer is never
  reused: a change to a lockfile or to source misses the cache from the
  layer that copies it.

Limitations:

- A run whose layers changed builds them again, and GitHub evicts cache
  entries unused for 7 days and caps a repository at 10 GB. Some runs are
  still slow.
- A pull request's run reads the default branch's cache but writes a cache
  only its own branch reads. A PR's first run is warm only for layers `main`
  already has.
- Every step after the export can read the cache token, including the tests
  and their dependencies. With it, code that runs on `main` could write a
  bad layer to the cache. That needs code merged to `main`, which can
  already change the build. `just setup` runs before the export.

Branch protection and required checks cannot be set from repository files.
They are listed in
[protected-paths.md](protected-paths.md#what-is-and-is-not-enforced).
