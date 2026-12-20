# 0002: Toolchain pinning with mise

- Status: accepted
- Date: 2026-12-20

## Context

The project needs exact versions of Node, pnpm, uv, just and Python on developer
machines (Windows included), in CI and in Docker builds. Pinning each tool
separately (`.nvmrc`, `packageManager`, setup actions with version inputs,
Dockerfile `ARG`s) duplicates versions across files, and those copies drift.

## Decision

- `mise.toml` is the single source of truth for node, pnpm, uv and just.
- `backend/.python-version` pins Python, which uv installs.
- Developers run `mise install`. CI uses `jdx/mise-action`.
- Docker build stages copy the mise binary from a digest-pinned `jdxcode/mise`
  image and install tools from the same `mise.toml`.
- `uv` enforces its minor version (`required-version` in
  `backend/pyproject.toml`), and pnpm enforces Node and pnpm through `engines`
  with `engineStrict`.

## Consequences

- Changing a tool version touches one file.
- mise itself is pinned in two places: the `Dockerfile` image and the CI action
  `version`. Locally, any recent mise works.
- mise becomes part of the trust chain. It verifies checksums of the tools it
  downloads.
- uv's `required-version` is a minor-version range, not the exact version.
  Dependabot runs its own bundled uv (0.13.7 when this was written), and an
  exact pin would make every Python update job fail. A uv run outside mise is
  therefore only checked to the minor version. When Dependabot's uv moves to a
  new minor version, its update jobs fail until the range is moved with it.
- The Playwright image tag is an exception: it must match `@playwright/test`
  (see the dependency policy).
- On Windows, `just` uses PowerShell, because `sh` is not reliably on the PATH
  there. Recipes are kept to one tool invocation per line so they behave the
  same in both shells. Only `test-e2e` needs per-OS variants.
