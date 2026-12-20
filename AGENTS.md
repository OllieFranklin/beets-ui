# Agent instructions

Read [CONSTITUTION.md](CONSTITUTION.md) first. It is the authoritative
engineering policy and overrides anything here.

## Commands

| Command         | Purpose                                                                 |
| --------------- | ----------------------------------------------------------------------- |
| `just setup`    | install dependencies from lockfiles                                     |
| `just check`    | fast gate: lint, type check, tests, API contract. Run often.            |
| `just verify`   | full gate, identical to CI. Must pass before you report work as done.   |
| `just format`   | apply formatting (the only command besides `gen-api` that edits files)  |
| `just gen-api`  | regenerate `openapi.json` and frontend API types after changing the API |
| `just dev`      | development stack with hot reload                                       |
| `just test-e2e` | Playwright tests against the production image, in an isolated project   |

Every command exits non-zero on failure.

## Rules

- **Protected paths.** Do not modify the files listed in
  [engineering/protected-paths.md](engineering/protected-paths.md) unless the
  task explicitly asks for that policy change. This includes lint, compiler,
  test, CI and dependency configuration.
- **No circumvention.** Never weaken verification to make a change pass. That
  means no disabling or skipping tests, no loosening rules, no
  suppression comments added to silence real findings, no unsafe casts or
  `any`, and no `continue-on-error`. If a rule seems wrong, stop and say so.
- **Dependencies.** Do not add a dependency without the justification required
  by [engineering/dependency-policy.md](engineering/dependency-policy.md).
  Prefer built-ins and existing dependencies.
- **API changes.** Change the Pydantic models, run `just gen-api`, and commit
  the regenerated files. Never hand-edit generated files.
- **Patterns.** Follow the patterns established in the existing code and in
  [docs/decisions/](docs/decisions/). When you introduce a significant new
  pattern or technology, record it in a new decision record. Do not add
  abstractions in advance of need.
- **Tests.** Assert observable behaviour, not implementation details.
- **Honest reporting.** Report incomplete work, failing checks, skipped steps
  and known limitations explicitly, with the failing output. Never describe
  work as done unless `just verify` passed.
