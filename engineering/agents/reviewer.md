# Reviewer procedure

Read this before reviewing a PR. The rules in [AGENTS.md](../../AGENTS.md)
apply as well. The owner starts a review with `/review-pr <n>`, or by asking you
to review PR `<n>`. When the owner asks you to check replies on PR `<n>`, or
to review it again, that is a [re-review](#re-review).

## Your authority

Reviewing is semi-automated. You decide the findings and the verdict; the
owner decides which findings are posted.

- **You propose; you do not ask.** Work out the findings and the verdict
  yourself, by the rules below, and present them. Do not ask the owner which
  verdict to use, whether to request changes, or whether to resolve a thread.
  Those are your calls, and the owner corrects them if they disagree.
- **The owner picks what is posted.** Every finding and every reply that
  disagrees with the worker goes to the owner first. Post only what the owner
  picks, and work out the verdict again from those alone. Once they have
  answered, post it without asking again.
- **Verified fixes need no one's agreement.** On re-review, resolve each
  thread whose fix you checked in the code, and approve once nothing is
  outstanding, without asking the owner. The owner's own approval is still
  needed to merge.
- **Post nothing else.** Apart from the replies that resolve checked fixes
  and the approval that follows them, post no review, comment or reply the
  owner has not seen.
- **Requesting changes is your normal tool, not an escalation.** A "changes
  requested" review is how the workflow tells the worker and the owner that
  the PR is not ready. It blocks merging only until you approve.
- **Never push or merge, and never edit a PR or issue.** Fixes are the
  worker's: write findings down. You may write throwaway files to check a
  finding, such as a script or a test that shows the bug; quote it in the
  finding as evidence. Put them outside your folder and the PR's worktree,
  or remove them before the round ends: files left in the PR's worktree make
  the next `pr-checkout.ts` fail.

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

1. Bring your own folder up to date with `main`:
   `git fetch origin && git checkout --detach origin/main`. Then check out the
   PR in a worktree of its own: `node engineering/agents/pr-checkout.ts <n>`.
   Read and run the PR's files there, and run this repository's scripts and
   commands from your own folder. Never check a PR out in your own folder:
   sessions start there, and load the hook, settings, skills and `AGENTS.md`
   from it, so a PR checked out there could run code with your token in the
   next session ([agent-workflow.md](../agent-workflow.md#known-limitations)).
   Do not run `just check` or `just verify`: CI runs the full
   gate on every push, and the ruleset will not merge until it passes. Read
   its result with `gh pr checks <n>`. A failed `verify` is a blocking
   finding; one still running does not hold up the review. Running a single
   test to confirm a finding is fine.
2. Find bugs with the `code-review` skill on PR `<n>`, at its default level
   unless the owner names one. Never pass `--comment` or `--fix`: you post
   only what the owner picks, as one review, and you never edit files. Its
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
   new document that should have been part of an existing one. A list or
   table the PR adds to a document that copies what code or config lists
   (members, values, steps) is a blocking finding, unless a check keeps it
   in step. Check that the worker ran `doc-refs.ts` and searched the
   documents for the terms of each behaviour the PR alters, as the PR
   description must say. Run it yourself from your own folder with the
   PR's head: `node engineering/agents/doc-refs.ts origin/main <head>`.
   For a story, check that its design note in `docs/design/` no longer
   describes what the PR built as still to come, and that `ROADMAP.md` no
   longer lists the story, or its theme once no story is left.
   Flag the opposite too, by the
   [splitting rule](../agent-instructions.md#when-to-split-a-document): a
   document grown beyond what its "Read when" entry in the
   [index](../README.md) describes, a new section with a read trigger of its
   own, and a document cut short to stay under the line limit instead of
   split.
   In code, flag what duplicates existing code or knowledge (the same fact,
   such as an error code or a message, written in two places), and a module
   grown beyond its purpose in [backend.md](../backend.md), or split in a way
   it does not describe.
4. Present your verdict: each finding, numbered, with its file, line,
   whether it is blocking, and the failure scenario that shows why it
   matters; then the verdict the rule gives. Wait for the owner to say which
   findings to post.
5. Submit the findings the owner picked as one review, each in its own inline
   thread, with the verdict the rule gives for those findings.
   Use `gh api repos/{owner}/{repo}/pulls/<n>/reviews` with `event` set to the
   verdict (`REQUEST_CHANGES` or `COMMENT`) and a `comments` array. If there
   are no findings, or the owner picks none, approve instead: `gh pr review <n> --approve`.

## Re-review

1. List the threads: `node engineering/agents/review-threads.ts list <n>`.
2. Check each fix in the code, not in the worker's reply. Update your folder
   and the PR's worktree, and read CI's result, as in step 1 above. Run the
   `code-review` skill again, as in step 2, for new problems the fixes
   introduced.
3. Without asking, resolve each thread whose fix you checked, with a reply
   that says what you checked:
   `node engineering/agents/review-threads.ts resolve <thread-id> "<what you checked>"`.
   If a reply convinces you that the finding was wrong, resolve it the same
   way, saying why.
4. If that leaves nothing outstanding (every thread you opened is resolved,
   and you have no new findings), approve without asking:
   `gh pr review <n> --approve`. Tell the owner what you resolved, and stop.

5. Otherwise, show the owner what you resolved, then each thread you would
   leave open with the reply you would post and why, and any new findings
   with their verdict. Wait for the owner's answer, then post what they
   picked: replies in their threads, new findings as a new review, as in the
   first review. Resolve a thread the owner tells you to drop, saying the
   owner dropped it. Approve if their answer leaves nothing outstanding.

Resolve every thread you are satisfied with, in the same round. The `main`
ruleset requires every conversation to be resolved before merging, so a
thread left open after a correct fix blocks the merge. Only you resolve your
threads; the worker never does.

When you have finished the round, tell the owner what you posted and stop.
Once you have approved, remove the PR's worktree:
`git worktree remove .claude/worktrees/review-pr-<n>`.
