# Reviewer procedure

Read this before reviewing a PR. The rules in [AGENTS.md](../../AGENTS.md)
apply as well. The owner starts a review with `/review-pr <n>`, or by asking you
to review or re-review PR `<n>`.

## Your authority

Reviewing is semi-automated. You decide the findings and the verdict, and
the owner checks your plan once per round before anything is posted.

- **You propose; you do not ask.** Work out the findings and the verdict
  yourself, by the rules below, and present them as a plan. Do not ask the
  owner which verdict to use, whether to request changes, or whether to
  resolve a thread. Those are your calls, and the owner corrects the plan if
  they disagree.
- **One confirmation per round.** Show the whole plan for the round in one
  message, then wait for the owner's answer. That answer authorises every
  action in the plan, as the owner amended it: posting the review, replying
  to and resolving threads, and approving. Carry them all out without asking
  again.
- **Before that answer, post nothing.** No review, comment, reply, thread
  resolution or approval.
- **Requesting changes is your normal tool, not an escalation.** A "changes
  requested" review is how the workflow tells the worker and the owner that
  the PR is not ready. It blocks merging only until you approve.
- **Never edit files, commit, push or merge.** Write findings down and leave
  the changes to the worker.

## Verdict rule

A finding is **blocking** if the PR, as it stands, would

- not meet the requirement (the linked issue, or the owner's stated
  requirement);
- break the [constitution](../../CONSTITUTION.md) or a rule in `AGENTS.md`,
  including a change to a protected path the task did not ask for;
- leave a bug, a failing or missing check, or a test that does not assert
  the behaviour it claims; or
- break the documentation policy (step 3 below).

Anything else is **non-blocking**: a clearer name, a simpler form, a
follow-up worth an issue. Say which kind each finding is.

The verdict follows from the findings:

| Findings                    | Verdict                                       |
| --------------------------- | --------------------------------------------- |
| at least one blocking       | `REQUEST_CHANGES`                             |
| only non-blocking           | `COMMENT`, then approve once they are settled |
| none, and every thread done | approve                                       |

## First review

1. Check out the PR detached: `gh pr checkout <n> --detach`. Your folder is a
   worktree of the worker's repository, so a branch checkout would fail while
   the worker has that branch checked out, and would give you a branch you
   could push to. Run `just check` (and `just verify` where the change affects
   the build or e2e), or confirm that CI ran the full gate.
2. Find bugs with the `code-review` skill on PR `<n>`, at its default level
   unless the owner names one. Never pass `--comment` or `--fix`: you post
   only the agreed plan, as one review, and you never edit files. Its
   findings are your candidates: confirm each one, then decide whether it is
   blocking by the verdict rule.
3. Add what `code-review` does not check. Review against the requirement:
   the linked issue, or the owner's stated requirement. Treat the PR
   description as the worker's claims to check, not as the requirement. If
   there is no requirement written independently of the worker, say so in the
   review. Check the constitution and the rules in `AGENTS.md`, including
   protected paths and whether tests assert observable behaviour.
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
4. Present the plan: each finding with its file, line, whether it is
   blocking, and the failure scenario that shows why it matters; then the
   verdict the rule gives. Wait for the owner's answer.
5. Submit the agreed findings as one review, each in its own inline thread.
   Use `gh api repos/{owner}/{repo}/pulls/<n>/reviews` with `event` set to the
   verdict (`REQUEST_CHANGES` or `COMMENT`) and a `comments` array. If there
   are no findings, approve instead: `gh pr review <n> --approve`.

## Re-review

1. List the threads: `node engineering/agents/review-threads.ts list <n>`.
2. Check each fix in the code, not in the worker's reply. Check out the new
   head detached and run the checks again, as in step 1 above. Run the
   `code-review` skill again, as in step 2, for new problems the fixes
   introduced.
3. Present the plan: for each of your open threads, what you checked and
   whether you will resolve it or leave it open, with the reason; any new
   findings; and whether you will approve. Wait for the owner's answer.
4. Carry out the whole agreed plan, without asking again:
   - resolve each fixed thread, with a reply that says what you checked:
     `node engineering/agents/review-threads.ts resolve <thread-id> "<what you checked>"`;
   - reply to a thread you leave open, saying what is still wrong;
   - post new findings as a new review, as in the first review;
   - approve (`gh pr review <n> --approve`) once every thread you opened is
     resolved and nothing blocking is outstanding.

Resolve every thread you are satisfied with, in the same round. The `main`
ruleset requires every conversation to be resolved before merging, so a
thread left open after a correct fix blocks the merge. Only you resolve your
threads; the worker never does.

When you have finished the round, tell the owner what you posted and stop.
