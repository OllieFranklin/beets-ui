# Agent workflow

How a change reaches `main`, why agents work under separate identities, and
which parts of that are enforced. Read this before changing the workflow, the
roles, the agents' tokens or local setup, or the `main` ruleset.

The step-by-step procedures are in [agents/worker.md](agents/worker.md),
[agents/reviewer.md](agents/reviewer.md) and
[agents/maintenance.md](agents/maintenance.md). The roles table in
[AGENTS.md](../AGENTS.md) is the only place that maps roles to GitHub
accounts. The GitHub settings themselves are listed in
[protected-paths.md](protected-paths.md#what-is-and-is-not-enforced).

## Why agents have their own identities

Constitution §5 requires work to be checked independently of the
implementor's judgement, and §3 asks us to minimise who can change
engineering enforcement.

- An agent acting with the owner's credentials can bypass any rule the owner
  can bypass. Its PRs cannot be approved by the owner either, because GitHub
  does not let a PR's author approve it.
- One machine account that both implements and reviews does not work either.
  It cannot approve or request changes on its own PR, so its verdict can only
  be a "Commented" review, which is not machine-readable. Implementer and
  reviewer are also indistinguishable in the audit trail, including who
  resolved each thread. The trial of that setup on PR #4 showed both problems.

So there are three roles: owner, worker and reviewer. The worker and the
reviewer are machine users with the Write role. They can push branches, open
PRs and review, but cannot administer the repository or bypass the ruleset.

## How a change reaches `main`

1. **Requirement.** The owner states the requirement and acceptance criteria,
   usually in an issue. This is the standard the work is judged against.
2. **Implementation.** The worker implements the change on a branch, runs
   `just verify` and opens a PR that reports what was done, what was not, and
   any failed checks.
3. **CI** runs `just verify` ([toolchain.md](toolchain.md#ci)).
4. **Independent review.** The reviewer, in its own session with fresh
   context, reviews the diff against the requirement. The PR description is
   the worker's own account of the change, so it is a set of claims to check,
   not the requirement. Reviewing is semi-automated, at the owner's request:
   the owner picks which findings are posted
   ([who decides what](#who-decides-what-in-review)).
5. **Merge.** The owner gives the second approval and squash-merges.

## What is enforced and what is convention

Enforced by the `main` ruleset and `.github/CODEOWNERS`:

- Every change needs a PR with 2 approvals and code-owner review, and the
  owner owns every path. The worker cannot approve its own PR, so a worker PR
  needs both the reviewer's approval and the owner's. Agents alone can never
  meet the merge requirements, and a Dependabot PR still needs the owner.
- Stale approvals are dismissed on every push, and the most recent push needs
  approval from someone other than its pusher. The reviewer therefore
  re-approves the final code, and a "changes requested" review blocks merging
  until the reviewer approves.
- The agents' tokens have no `workflow` scope, so agents cannot change
  `.github/workflows/`.

Conventions, which the platform does not enforce:

- **The reviewer posts only findings and disagreeing replies the owner
  picked.** Resolving checked fixes and approving need no agreement. This is
  set out in the reviewer procedure.
- **Only the reviewer resolves its threads.** GitHub lets anyone with write
  access resolve any thread, but the audit trail shows which account did.
- **The reviewer does not push, merge or edit PRs and issues.** It may write
  throwaway files to check a finding, because evidence that runs is stronger
  than a described scenario, and files that are never pushed change nothing.
  Classic tokens cannot
  separate reviewing from pushing, so the reviewer's token could push. Local
  deny rules (below) make that unlikely, and the ruleset makes it harmless:
  the last pusher's approval does not count, and the owner's approval is still
  required.
- **The owner's own PRs are merged after the reviewer's approval.** The owner
  is the only code owner, so their PRs cannot get a code-owner approval. They
  are merged through the admin "pull requests only" bypass.

## Maintenance runs

Feature PRs are reviewed only for their own diff, so problems that build up
across PRs go unseen (constitution §8). A maintenance run looks for them in
one area of the code, by the [maintenance procedure](agents/maintenance.md).

- **The worker account runs it,** in a session the owner starts in the
  worker's folder with `/maintenance [area]`. It needs no account, folder or
  token of its own: it reads the code and files issues, which the worker can
  already do.
- **It files issues, never PRs.** It reports its findings in the session, and
  files issues only for those the owner picks. Each issue is then
  implemented through the normal worker flow. It changes no tracked file;
  this is a convention, not enforced.
- **When to start one** is the owner's call. As a guide: after five or so
  merged feature PRs, or before a large feature in an area. A scheduled run
  could follow once the procedure has proved itself.
- **Closed run logs are the record.** Each run files one, labelled
  `maintenance`, and closes it. The next run reads them to choose an area
  and to skip findings the owner already declined, so no file in the
  repository is needed.

## Local setup

- Each role works in its own folder: the main checkout for the worker, a
  `git worktree` for the reviewer. Each folder has its own git-ignored
  `.claude/settings.local.json`, which sets `GH_TOKEN` and the git author and
  committer identity.
- Claude Code worktrees (`claude --worktree <name>`, under
  `.claude/worktrees/`) give one session its own checkout inside a role's
  folder. `.worktreeinclude` copies the folder's `.claude/settings.local.json`
  into each new worktree, so the session keeps the folder's account. Check
  with `gh api user --jq .login`. `.env` is not copied; see
  [architecture.md](architecture.md#instance-isolation).
- Git fetches credentials through `gh auth git-credential`, so each agent
  session acts as its folder's account, while the owner's own terminals act as
  the owner.
- Tokens are classic, with only the `public_repo` scope and a 90-day expiry.
  Fine-grained tokens cannot reach a repository the account only collaborates
  on. Rotate each token before it expires.
- The reviewer's settings also deny `git push`, `gh pr merge`, and the `gh`
  commands that edit, close or reopen PRs and issues. They cannot deny
  everything: posting a review needs `gh api`, which can also edit an issue.
- A `SessionStart` hook in `.claude/settings.json` runs
  [session-role.ts](agents/session-role.ts), which tells each session its
  role and the procedure to read before starting. Without it, agents
  started work without checking their account. If the account has
  no agent role, or `gh` fails, the note tells the session to post nothing.
- `/review-pr <n>` (`.claude/skills/review-pr/`) starts a review. It only points to
  the [reviewer procedure](agents/reviewer.md), which stays the one source.
  `/maintenance [area]` (`.claude/skills/maintenance/`) does the same for the
  [maintenance procedure](agents/maintenance.md).

## Who decides what in review

The reviewer works out the findings and the verdict itself, by the verdict
rule in its procedure. The owner picks which findings, and which replies
that disagree with the worker, are posted. On re-review the reviewer resolves
threads whose fixes it has checked, and approves once nothing is
outstanding, without asking: the owner's approval is still needed to merge,
so this costs no control. Leaving the verdict and each step to the owner
made the reviewer stop to ask whether to request changes or resolve each
thread.

Requesting review on GitHub does not start a review. The owner starts the
reviewer's session, and tells it to check replies once the worker has
answered.

## Known limitations

- The tokens sit in plain text on the owner's machine.
- The owner's review effort is the bottleneck. Auto-merge for low-risk PRs
  (green CI, reviewer approval, no protected paths touched) could be
  introduced once the review stage has proven reliable.
- The owner starts each role's session and passes work between them.
  Automating that hand-off has not been decided.
- Anything the reviewer runs from a PR, such as a test that confirms a
  finding, runs with the reviewer's token, and could approve the PR or push.
  So the reviewer's own folder stays on `main` and each PR is checked out in
  a worktree of its own
  ([pr-checkout.ts](agents/pr-checkout.ts)): otherwise a PR could change the
  hook, settings, skills or `AGENTS.md` that the next reviewer session loads,
  and run its code before any review. Running PR code on purpose is still
  possible. The damage is limited by the ruleset: an approval from the
  account that last pushed does not count, and the owner's approval is
  always needed.
