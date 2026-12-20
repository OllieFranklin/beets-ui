# 0009: Separate worker and reviewer identities

- Status: accepted (amends 0008), amended by [0011](0011-owner-endorsement-of-issues.md)
- Date: 2026-12-20

## Context

Under 0008, one machine user both implemented and reviewed changes. The first
trial of that flow (PR #4) showed the limits:

- GitHub does not let an account approve or request changes on its own PR, so
  the reviewer could only leave "Commented" reviews. Its verdict was not
  machine-readable.
- Implementer and reviewer were indistinguishable in the audit trail,
  including who resolved each review thread.
- The requirement was taken from the PR description, which is the
  implementer's own account of the change.

## Decision

- **Two machine users, both with the Write role:**
  - `OllieFranklinWorker` (formerly `OllieFranklinBot`) implements changes and
    opens PRs.
  - `OllieFranklinReviewer` reviews them. It submits Approve or Request changes
    reviews, and resolves the threads it opened once it has checked the fixes.

  The role procedures are in `AGENTS.md`.

- **Two approvals.** The `main` ruleset requires 2 approvals, and `CODEOWNERS`
  makes the owner the code owner of every path (`*`). The worker cannot
  approve its own PR, so a worker PR can only be merged with the reviewer's
  approval and the owner's. Agents alone can never meet the merge
  requirements. A Dependabot PR, for example, still needs the owner.
- **The reviewer judges against an independent requirement.** That is the
  owner's issue or stated requirement. The PR description is a set of claims
  to check.
- **Local setup.**
  - Each role works in its own folder (the main checkout for the worker, a
    `git worktree` for the reviewer). Each folder has its own git-ignored
    `.claude/settings.local.json` setting `GH_TOKEN` and the git author and
    committer identity.
  - Git fetches credentials through `gh auth git-credential`, so each session
    acts as its folder's account.
  - Tokens are classic, with the `public_repo` scope only and a 90-day expiry.
    Fine-grained tokens cannot reach a repository the account only
    collaborates on.
  - The reviewer's settings also deny the edit tools, `git commit`,
    `git push`, `git merge` and `gh pr merge`.

## Consequences

- A "changes requested" review from the reviewer blocks merging until the
  reviewer approves. Stale approvals are dismissed on every push, so the
  reviewer re-approves the final code.
- Classic tokens cannot separate reviewing from pushing, so the reviewer's
  token could push. The local deny rules make that unlikely. The ruleset makes
  it harmless: the last pusher's approval does not count, and the owner's
  approval is still required.
- GitHub lets anyone with write access resolve any thread. "Only the reviewer
  resolves its threads" is a convention, but the audit trail now shows which
  account resolved each thread.
- The owner still starts each role's session and passes work between them.
  Automating that hand-off is not yet decided.
- The owner's own PRs cannot get a code-owner approval, because the owner is
  the only code owner. They are merged through the admin "pull requests only"
  bypass, after the reviewer's approval.
