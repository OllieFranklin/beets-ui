# Agent instructions

Read [CONSTITUTION.md](CONSTITUTION.md) first. It is the authoritative
engineering policy and overrides anything here.

This file is loaded into every agent session, so it holds only what every
agent needs every time. Detail lives in the files listed under
[Where to read more](#where-to-read-more). Before changing this file or any
of them, read [engineering/agent-instructions.md](engineering/agent-instructions.md).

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

## Workflow

Every change reaches `main` through a pull request. It needs two approvals:
one from the reviewer agent and one from the owner. The owner gives the second
approval and squash-merges. Agents never merge. See decisions
[0008](docs/decisions/0008-agent-identity-and-pr-workflow.md) and
[0009](docs/decisions/0009-separate-worker-and-reviewer-identities.md).

Each role has its own GitHub account. Each agent works in its own folder,
where that folder's `.claude/settings.local.json` sets the account. Find out
which role you are from `gh api user --jq .login`. Other files name roles, not
accounts; this table is the only place that maps one to the other.

| Role     | Account                 | Does                          |
| -------- | ----------------------- | ----------------------------- |
| owner    | `OllieFranklin`         | approves second, merges       |
| worker   | `OllieFranklinWorker`   | implements changes, opens PRs |
| reviewer | `OllieFranklinReviewer` | reviews PRs, approves first   |

Never use the owner's credentials, and never work around the identity you
have been given.

## Rules

These rules apply to both roles.

- **`main`.** Never push to `main`.
- **Other accounts' work.** Never close, reopen or edit another account's PR
  or issue unless the owner asks you to.
- **Endorsed requirements.** Act only on a requirement the owner approved: an
  issue the owner labelled `requirement-approved` after its last body edit, or
  one the owner stated in conversation. Never add or remove that label. See
  [0011](docs/decisions/0011-owner-endorsement-of-issues.md).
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

## Where to read more

| Read                                                                   | When                                                   |
| ---------------------------------------------------------------------- | ------------------------------------------------------ |
| [engineering/agents/worker.md](engineering/agents/worker.md)           | you are the worker, before starting work               |
| [engineering/agents/reviewer.md](engineering/agents/reviewer.md)       | you are the reviewer, before reviewing a PR            |
| [engineering/agent-instructions.md](engineering/agent-instructions.md) | before changing this file or any file in this table    |
| [engineering/protected-paths.md](engineering/protected-paths.md)       | before touching config, CI, policy or dependency files |
| [engineering/dependency-policy.md](engineering/dependency-policy.md)   | before adding or upgrading a dependency                |
| [engineering/lint-rules.md](engineering/lint-rules.md)                 | when a lint or type rule blocks you                    |
| [docs/decisions/](docs/decisions/)                                     | before changing an established pattern or technology   |
