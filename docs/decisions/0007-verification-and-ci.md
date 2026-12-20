# 0007: Verification pipeline and CI

- Status: accepted
- Date: 2026-12-20

## Context

Agents need fast feedback while working, and one authoritative gate before
merging. Local runs and CI must not drift apart.

## Decision

- `just check` is the fast gate: lint, type check, unit, component and property
  tests, and the API contract check.
- `just verify` runs `check` plus a formatting check, the dependency audit, the
  production image build and the Playwright tests against that image.
- Verification never modifies files. Only `just format` and `just gen-api`
  write files.
- CI (`.github/workflows/ci.yml`) runs `just setup` then `just verify` on
  Ubuntu. It has read-only `contents` permission, actions pinned by SHA and no
  `continue-on-error`.
- Checks run natively on the host through uv and pnpm. Dev servers and
  Playwright run in Docker.
- There are no coverage or mutation-score thresholds yet.

## Consequences

- CI is exactly `just verify`, so a green local `verify` predicts a green CI
  run, apart from network-dependent audit results.
- Branch protection and required checks cannot be set from repository files.
  See `engineering/protected-paths.md`.
