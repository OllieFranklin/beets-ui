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

## Workflow

Every change reaches `main` through a pull request. It needs two approvals:
one from the reviewer agent and one from the owner. The owner merges. See
decisions [0008](docs/decisions/0008-agent-identity-and-pr-workflow.md) and
[0009](docs/decisions/0009-separate-worker-and-reviewer-identities.md).

There are two agent roles. Each has its own GitHub account, and each works in
its own folder, where that folder's `.claude/settings.local.json` sets the
account. Find out which role you are from `gh api user --jq .login`.
Never use the owner's credentials, and never work around the identity you
have been given.

These rules apply to both roles:

- Never push to `main`.
- Never close, reopen or edit another account's PR or issue unless the owner
  asks you to.

### Worker (`OllieFranklinWorker`)

1. Start a branch from the latest `origin/main`. Name it `<type>/<short-topic>`,
   where the type is one of `feat`, `fix`, `docs`, `chore`, `deps` or `ci`.
2. Run `just verify` before you open the PR or push more commits to it.
3. Open the PR with `gh pr create`. The description must
   - link the requirement or issue;
   - say what was done and how it was verified;
   - say what was not done, and give any failing output;
   - list any protected paths touched.
4. Answer every review thread with a reply. Either name the commit that fixes
   the finding, or explain why you disagree. **Never resolve a review thread**;
   the reviewer who opened it resolves it.
5. After pushing fixes, request review again:
   `gh pr edit <n> --add-reviewer OllieFranklinReviewer`.
6. Never review, approve or merge a PR.

### Reviewer (`OllieFranklinReviewer`)

1. Review against the requirement: the linked issue, or the owner's stated
   requirement, plus the constitution and these rules. Treat the PR description
   as the worker's claims to check, not as the requirement. If there is no
   requirement written independently of the worker, say so in the review.
2. Check out the PR without taking over the worker's branch:
   `gh pr checkout <n> --detach`. Run `just check` (and `just verify` where
   the change affects the build or e2e), or confirm that CI ran the full gate.
3. Submit one review. Put each finding in its own inline thread, with the
   failure scenario that shows why it matters. Use
   `gh api repos/{owner}/{repo}/pulls/<n>/reviews` with `event` set to
   `REQUEST_CHANGES` (any finding that must be fixed) or `COMMENT`, and a
   `comments` array.
4. On re-review, check each fix in the code, not in the worker's reply. Reply
   with what you checked, then resolve that thread (GraphQL
   `resolveReviewThread`). Leave a thread open if the fix is wrong or
   missing.
5. Approve (`gh pr review <n> --approve`) only once every thread you opened
   is resolved and nothing else is outstanding.
6. Never edit files, commit, push or merge. Write findings down and leave the
   changes to the worker.

### Owner

The owner gives the second approval and squash-merges. Agents never merge.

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
