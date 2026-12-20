# 0003: Single-container production image

- Status: accepted
- Date: 2026-12-20

## Context

beets-ui will be distributed as a Docker image that users run themselves,
similar to Navidrome or Sonarr. The frontend and API should share one origin,
so no CORS configuration is needed and no backend port is exposed separately.

## Decision

- One image (the `prod` Dockerfile target). FastAPI serves the built Vite assets
  with `StaticFiles` alongside `/api`.
- The image runs as non-root user `beets-ui` (uid 10001) and has a
  `HEALTHCHECK` on `/api/health`. Uvicorn runs as PID 1 in exec form, so
  SIGTERM triggers a graceful shutdown.
- It is configured by environment variables only, and depends on no
  Compose-only services.
- Development uses separate containers: uvicorn `--reload` and the Vite dev
  server with HMR. Vite proxies `/api`, so development also has a single origin.

## Consequences

- One artifact and one process, with no reverse-proxy configuration to
  maintain.
- Static assets are served by uvicorn. That is adequate for a single-user
  self-hosted app, and a reverse proxy can be placed in front by the operator.
- There is no SPA history fallback yet because there is no client-side router.
  Unknown `/api/*` paths return JSON 404s, which a property test verifies.

## Deferred

These are deferred until there is a requirement:

- the image release workflow, registry, versioning and multi-arch builds;
- the user-facing volume layout (`/config`, `/music`) and PUID/PGID user
  mapping;
- image size reduction (currently about 320 MB, mostly the standalone Python
  runtime and Debian).
