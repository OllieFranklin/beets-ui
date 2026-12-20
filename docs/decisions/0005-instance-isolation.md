# 0005: Isolation of concurrent instances

- Status: accepted
- Date: 2026-12-20

## Context

Several instances must run on one host at once: different checkouts, branches
or agents. Verification must not conflict with a running instance.

## Decision

- Every Docker resource is namespaced by the Compose project name. There are
  no `container_name`s, fixed network or volume names, or global image tags.
  Images are named `<project>-<service>`.
- `just` exports `COMPOSE_PROJECT_NAME`. It comes from `.env` when set,
  otherwise from `beets-ui-<first 8 hex of sha256(checkout path)>`. Separate
  checkouts are therefore isolated by default and stable across runs.
- Published host ports (`DEV_PORT`, `APP_PORT`) and the bind address
  (`BIND_ADDRESS`, default `127.0.0.1`) are configurable per instance.
  Container ports are fixed: 8000 for the backend and prod, 5173 for Vite.
- Only the entry point is published. The dev backend is reachable only on the
  project network, through Vite's proxy.
- `just test-e2e` runs in a fresh `beets-ui-e2e-<uuid>` project. Its app
  service (`e2e-app`) publishes no ports, and the recipe removes its
  containers, network and images afterwards, including on failure.
- There is no persistent state yet. Future Beets library or music mounts must
  be explicit per-instance configuration and must never be implicit host paths.

## Consequences

- Two checkouts can run `just dev` or `just prod` at once if their ports differ.
  A port clash fails loudly at startup.
- Plain `docker compose` commands (without `just`) fall back to the directory
  name as the project name unless `COMPOSE_PROJECT_NAME` is set in `.env`.
- Hot reload uses `docker compose watch` (file sync), not bind mounts. File
  events from bind mounts are unreliable on Docker Desktop for Windows, and
  avoiding them keeps host filesystem access out of the containers.
