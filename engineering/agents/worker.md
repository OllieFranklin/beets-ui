# Worker procedure

Read this before starting work as the worker. The rules in
[AGENTS.md](../../AGENTS.md) apply as well.

1. Start a branch from the latest `origin/main`. Name it `<type>/<short-topic>`,
   where the type is one of `feat`, `fix`, `docs`, `chore`, `deps` or `ci`.
   The name is a convention; nothing checks it.
2. Keep the documents true to the change, before you open the PR:
   - Run `node engineering/agents/doc-refs.ts origin/main`. It lists the
     files and names your commits remove or rename, and the Markdown lines
     that still mention each. Its output is leads, not failures: fix each
     line the change has made wrong.
   - Search the Markdown for the terms of each behaviour the change alters
     (`git grep -n -i "<term>" -- "*.md"`), which the script cannot find,
     and fix what is no longer true.
   - For a story: remove from its design note in `docs/design/` what the
     story built, or replace it with a link into `engineering/`. Remove the
     story from `ROADMAP.md`, and its theme if no story is left in it.
   - Do not copy into a document what code or config already lists
     ([documentation policy](../agent-instructions.md#living-documentation)).
3. Run `just verify` before you open the PR or push more commits to it.
4. Open the PR with `gh pr create`. The description must
   - link the requirement or issue;
   - say what was done and how it was verified;
   - say what was not done, and give any failing output;
   - list any protected paths touched;
   - say which leads `doc-refs.ts` gave, and which terms you searched the
     documents for.
5. Answer every review thread with a reply. Either name the commit that fixes
   the finding, or explain why you disagree. **Never resolve a review thread**;
   the reviewer who opened it resolves it.
6. After opening the PR, and again after pushing fixes, request review:
   `gh pr edit <n> --add-reviewer <reviewer account>`, with the reviewer's
   account from the roles table in `AGENTS.md`. This only marks the PR as
   waiting for review on GitHub. **It does not start a review**: nothing
   watches for it, and the owner starts the reviewer's session by hand. So
   tell the owner that PR `<n>` is ready for review, or re-review, and end
   your turn. Do not wait or poll for the review.
7. Never review, approve or merge a PR.
8. Never edit the issue you are implementing. If the requirement looks wrong
   or incomplete, propose the change in a comment on the issue for the owner
   to decide.
