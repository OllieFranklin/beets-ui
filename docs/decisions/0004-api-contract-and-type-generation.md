# 0004: API contract and frontend type generation

- Status: accepted
- Date: 2026-12-20

## Context

Hand-maintained Python and TypeScript API models drift apart. We want the
backend's Pydantic models to be the only definition of the API.

## Decision

- `beets-ui-openapi write` exports FastAPI's OpenAPI schema to `openapi.json` at
  the repository root. The output is deterministic: keys are sorted and line
  endings are LF.
- `openapi-typescript` generates `frontend/src/api/schema.d.ts` from it.
- Both files are committed. `just gen-api` regenerates them, and
  `just check-api` fails if either is stale, using the tools' own check modes
  (`beets-ui-openapi check` and `openapi-typescript --check`). The check never
  modifies the working tree.
- The frontend calls the API through `openapi-fetch`, a client of about 6 kB
  typed by the generated `paths`. There is no custom API layer.

## Consequences

- A backend change that alters the API fails CI until the contract and types
  are regenerated, which makes contract changes visible in review.
- Responses are not validated at runtime in the browser. The backend is
  same-origin and generated from the same contract, so the types are trusted.
  Add runtime validation if an untrusted boundary appears.
- openapi-typescript 7.x declares a TypeScript 5 peer. It is widened to 6.0
  with a documented override, and `check-api` verifies its output.
