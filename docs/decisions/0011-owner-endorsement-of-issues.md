# 0011: Owner endorsement of issues

- Status: accepted (amends 0009)
- Date: 2026-12-20

## Context

Under 0009, the reviewer judges a PR against an independent requirement: the
owner's issue or stated requirement. In practice agents draft many issues, and
those issues show the worker as their author (for example #7). Nothing marked
which issues the owner had approved, and nothing detected an issue being
edited after approval. A worker could therefore write, or rewrite, the
requirement it is then judged against.

## Decision

- **Endorsement marker.** An issue is endorsed when the owner added the
  `requirement-approved` label after the most recent edit to the issue body.
  Any later body edit, by anyone, ends the endorsement until the owner adds
  the label again.
- **Agents never add or remove the label.**
- **The worker** starts work only on an endorsed issue. To change a
  requirement it proposes the change in a comment, or edits the issue and asks
  the owner to endorse it again.
- **The reviewer** checks every issue a PR links before reviewing, and reports
  an unendorsed issue in the review.
- **The check is a script**, `engineering/agents/check-endorsement.ts`, run
  as `just check-endorsement <n>`, so it is the same every time. It reads the
  label's most recent `labeled` event from the issue timeline and the body's
  `lastEditedAt`, and prints
  `ENDORSED` or `UNENDORSED` with the reason. It takes the owner from the
  repository's owner, so it names no account.
- **The reviewer runs the check on `main`.** It starts each review by
  checking out `origin/main` detached, runs the check there, and only then
  checks out the PR. The recipe and the script both come from `main`, so a PR
  that changes either is judged by the version already there. Each review
  also starts from a known state, not from the last PR reviewed.
- **Requirements stated in conversation** remain allowed. The PR says so, and
  the reviewer notes that the requirement could not be checked independently.

## Consequences

- The owner can let agents draft issues and approve them with one label,
  without writing each issue by hand.
- This is a convention, not an enforced control. Both agent accounts have the
  Write role, so either can add or remove the label, and either can edit an
  issue. The check **detects** a break (a label added by another account, or
  an edit after the label) but does not **prevent** it. Removing the label is
  not a detectable break: the issue simply becomes unendorsed.
- The check covers the body only. A title change does not end the
  endorsement.
- Timestamps have one-second resolution. An edit in the same second as the
  label counts as after it, so the check errs towards unendorsed.
- The check reads the last 100 `labeled` events of an issue. An issue with
  more than that would be misjudged; none is expected.
- Enforcing the label through GitHub settings or Actions (for example a
  workflow that removes labels added by anyone but the owner) was left out.
  It is worth revisiting if the convention is broken.
