# 0001: Technology stack

- Status: accepted
- Date: 2026-12-20

## Context

beets-ui is a web frontend for Beets, a Python music library manager. It will be
self-hosted and maintained mostly by coding agents, so the stack must catch
defects mechanically and stay small.

## Decision

- **Backend:** Python 3.15 with FastAPI, Pydantic and uvicorn. uv manages
  dependencies and Python itself. Ruff formats and lints, basedpyright
  type-checks in `all` mode, and tests use pytest with Hypothesis.
- **Frontend:** Vue 3 (Composition API, `<script setup>`) with TypeScript 6.0
  and Vite. pnpm manages dependencies. ESLint (typescript-eslint
  `strictTypeChecked` plus eslint-plugin-vue) lints, vue-tsc type-checks,
  Prettier formats, and tests use Vitest with @vue/test-utils, jsdom and
  fast-check.
- **API client:** openapi-typescript generates types and openapi-fetch is the
  thin client (see 0004).
- **Cross-cutting:** Playwright for browser acceptance tests, Docker Compose,
  just, mise (see 0002), GitHub Actions and Dependabot.

## Consequences

- Python on the backend gives direct access to Beets as a library later.
- The strictest available type checkers on both sides make agent-written code
  fail early.
- TypeScript is held at 6.0 because typescript-eslint 8.x supports `<6.1`.
  TypeScript 7 (the native port) is adopted when the lint toolchain supports it.
- Starlette's TestClient now requires `httpx2`, which replaces `httpx` as a
  development dependency.
- No router, state library, component library or CSS framework. These are
  added only when features need them.
