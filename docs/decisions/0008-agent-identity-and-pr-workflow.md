# 0008: Agent identity and pull-request workflow

- Status: accepted, amended by [0009](0009-separate-worker-and-reviewer-identities.md)
- Date: 2026-12-20

## Context

Constitution §5 requires work to be checked independently of the implementor's
judgement, and §3 asks us to minimise who can change engineering enforcement.
The bootstrap commit was pushed straight to `main` with the owner's
credentials and no review. Because agents ran as the owner, they could bypass
any rule the owner could bypass. Their PRs could not have been approved
either, since GitHub does not let a PR's author approve it.

## Decision

- **A separate identity for agents.** Agents act as the machine user
  `OllieFranklinBot`.
  - It has the Write role: it can push branches and open PRs, but cannot
    administer the repository or bypass rulesets.
  - Its classic token has only the `repo` scope. Without `workflow` scope it
    cannot change `.github/workflows/`.
  - Locally, Claude Code sessions get the token and the bot's commit identity
    from environment variables in `.claude/settings.local.json`, which is
    git-ignored. Git fetches credentials through `gh auth git-credential`, so
    agent sessions push as the bot while the owner's own terminals push as the
    owner.
- **Every change goes through a pull request.** The `main` ruleset (described
  in `engineering/protected-paths.md`) requires:
  - a PR with 1 approval;
  - code-owner review;
  - approval of the most recent push;
  - the `verify` check.

  Agents push branches and open PRs. They never push to or merge into `main`.

- **Review happens in stages:**
  1. **Requirement.** The owner states the requirement and acceptance
     criteria, usually in an issue. This is the standard the work is judged
     against.
  2. **Implementation.** An agent implements the change on a branch, runs
     `just verify` and opens a PR. The PR reports what was done, what was not
     done, and any failed checks.
  3. **CI.** The pipeline runs `just verify`.
  4. **Independent review.** A separate agent session with fresh context
     reviews the diff against the requirement, not against the implementer's
     own summary, and posts its findings on the PR. Today this means running
     `/code-review <PR>` in a new session.
  5. **Merge.** The owner approves and squash-merges.
- The owner can merge their own PRs through the "pull requests only" admin
  bypass, but cannot push to `main` directly.

## Consequences

- No change reaches `main` without CI and an approval from someone other than
  whoever pushed last. For agent changes, that someone is the owner.
- The owner's review effort is the bottleneck. Auto-merge for low-risk PRs
  (green CI, reviewer approval, no protected paths touched) may be introduced
  once the review stage has proven reliable. That would need its own decision
  record.
- The independent review stage is a working practice, not something the
  platform enforces. Nothing yet blocks a merge when no review has been posted.
- The bot's token sits in plain text on the owner's machine. It is limited to
  one repository's contents and PRs, and expires after 90 days. Rotate it
  before it expires.
