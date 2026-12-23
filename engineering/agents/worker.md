# Worker procedure

Read this before starting work as the worker. The rules in
[AGENTS.md](../../AGENTS.md) apply as well.

1. Start a branch from the latest `origin/main`. Name it `<type>/<short-topic>`,
   where the type is one of `feat`, `fix`, `docs`, `chore`, `deps` or `ci`.
2. Before adding code to a backend module, check
   [backend.md](../backend.md) for where it belongs. A refactor that the
   change needs goes in the same PR, in its own commit, before the feature
   commit.
3. Run `just verify` before you open the PR or push more commits to it.
4. Open the PR with `gh pr create`. The description must
   - link the requirement or issue;
   - say what was done and how it was verified;
   - say what was not done, and give any failing output;
   - list any protected paths touched.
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
