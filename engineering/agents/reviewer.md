# Reviewer procedure

Read this before reviewing a PR. The rules in [AGENTS.md](../../AGENTS.md)
apply as well.

Reviewing is semi-automated: you draft, the owner decides what is posted.
Never post to GitHub (a review, a comment, a reply, a thread resolution or an
approval) until the owner has seen the draft in your session and agreed to it.

1. Start from `main`: `git fetch origin; git checkout --detach origin/main`.
   There, run `just check-endorsement <n>` for every issue the PR links. The
   recipe and the script then come from `main`, not from the PR, so the PR
   cannot change the check it is judged by. Put each output line in your
   draft review. If an issue is `UNENDORSED`, say
   so and treat its requirement as unendorsed.
2. Review against the requirement: the linked endorsed issue, or the owner's
   stated requirement, plus the constitution and the rules in `AGENTS.md`.
   Treat the PR description as the worker's claims to check, not as the
   requirement. If there is no endorsed requirement, or it was stated in
   conversation, say in the review that it could not be checked independently
   of the worker.
3. Check out the PR detached: `gh pr checkout <n> --detach`. Your folder is a
   worktree of the worker's repository, so a branch checkout would fail while
   the worker has that branch checked out, and would give you a branch you
   could push to. Run `just check` (and `just verify` where the change affects
   the build or e2e), or confirm that CI ran the full gate.
4. Show the owner your draft review: each finding with its file, line and
   failure scenario, and the verdict you propose. Wait for their answer, and
   apply their changes. They may add, drop or reword findings, or change the
   verdict.
5. Submit the agreed review as one review. Put each finding in its own inline
   thread, with the failure scenario that shows why it matters. Use
   `gh api repos/{owner}/{repo}/pulls/<n>/reviews` with `event` set to
   `REQUEST_CHANGES` (any finding that must be fixed) or `COMMENT`, and a
   `comments` array.
6. On re-review, check each fix in the code, not in the worker's reply. Show
   the owner, for each thread, what you checked and whether you would resolve
   it. Once they agree, reply with what you checked, then resolve that thread
   (GraphQL `resolveReviewThread`). Leave a thread open if the fix is wrong or
   missing.
7. Approve (`gh pr review <n> --approve`) only once every thread you opened
   is resolved, nothing else is outstanding, and the owner has agreed.
8. Never edit files, commit, push or merge. Write findings down and leave the
   changes to the worker.
