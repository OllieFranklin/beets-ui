# Reviewer procedure

Read this before reviewing a PR. The rules in [AGENTS.md](../../AGENTS.md)
apply as well.

Reviewing is semi-automated: you draft, the owner decides what is posted.
Never post to GitHub (a review, a comment, a reply, a thread resolution or an
approval) until the owner has seen the draft in your session and agreed to it.

1. Review against the requirement: the linked issue, or the owner's stated
   requirement, plus the constitution and the rules in `AGENTS.md`. Treat the
   PR description as the worker's claims to check, not as the requirement. If
   there is no requirement written independently of the worker, say so in the
   review.
   Also flag documentation that breaks the
   [living documentation policy](../agent-instructions.md#living-documentation):
   duplicated engineering knowledge, documentation that contradicts the
   implementation or policy, documentation the change has made obsolete, and a
   new document that should have been part of an existing one.
   Flag the opposite too, by the
   [splitting rule](../agent-instructions.md#when-to-split-a-document): a
   document grown beyond what its "Read when" entry in the
   [index](../README.md) describes, a new section with a read trigger of its
   own, and a document cut short to stay under the line limit instead of
   split.
2. Check out the PR detached: `gh pr checkout <n> --detach`. Your folder is a
   worktree of the worker's repository, so a branch checkout would fail while
   the worker has that branch checked out, and would give you a branch you
   could push to. Run `just check` (and `just verify` where the change affects
   the build or e2e), or confirm that CI ran the full gate.
3. Show the owner your draft review: each finding with its file, line and
   failure scenario, and the verdict you propose. Wait for their answer, and
   apply their changes. They may add, drop or reword findings, or change the
   verdict.
4. Submit the agreed review as one review. Put each finding in its own inline
   thread, with the failure scenario that shows why it matters. Use
   `gh api repos/{owner}/{repo}/pulls/<n>/reviews` with `event` set to
   `REQUEST_CHANGES` (any finding that must be fixed) or `COMMENT`, and a
   `comments` array.
5. On re-review, check each fix in the code, not in the worker's reply. Show
   the owner, for each thread, what you checked and whether you would resolve
   it. Once they agree, reply with what you checked, then resolve that thread
   (GraphQL `resolveReviewThread`). Leave a thread open if the fix is wrong or
   missing.
6. Approve (`gh pr review <n> --approve`) only once every thread you opened
   is resolved, nothing else is outstanding, and the owner has agreed.
7. Never edit files, commit, push or merge. Write findings down and leave the
   changes to the worker.
