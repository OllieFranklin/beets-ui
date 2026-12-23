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

- `just check` is the fast gate for use while working: lint, suppression
  check, the backend file-length check, type check, unit, component and property tests, the API contract
  check and the agent docs check.
- `just verify` is the one authoritative gate before merging. It runs `check`
  plus a formatting check, the dependency audit, the production image build,
  the image's container tests (`just test-image`) and the Playwright tests
  against that image.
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

## CI

`.github/workflows/ci.yml` runs `just setup` and then `just verify` on Ubuntu,
with read-only `contents` permission, actions pinned by commit SHA and no
`continue-on-error`.

Because CI is exactly `just verify`, a green local `verify` predicts a green
CI run, apart from the network-dependent audit
([dependency-policy.md](dependency-policy.md#limitations)).

Branch protection and required checks cannot be set from repository files.
They are listed in
[protected-paths.md](protected-paths.md#what-is-and-is-not-enforced).
