# Worker procedure

Read this before starting work as the worker. The rules in
[AGENTS.md](../../AGENTS.md) apply as well.

1. Start a branch from the latest `origin/main`. Name it `<type>/<short-topic>`,
   where the type is one of `feat`, `fix`, `docs`, `chore`, `deps` or `ci`.
2. Run `just verify` before you open the PR or push more commits to it.
3. Open the PR with `gh pr create`. The description must
   - link the requirement or issue;
   - say what was done and how it was verified;
   - say what was not done, and give any failing output;
   - list any protected paths touched.
4. Answer every review thread with a reply. Either name the commit that fixes
   the finding, or explain why you disagree. **Never resolve a review thread**;
   the reviewer who opened it resolves it.
5. After pushing fixes, request review again:
   `gh pr edit <n> --add-reviewer <reviewer account>`, with the reviewer's
   account from the roles table in `AGENTS.md`.
6. Never review, approve or merge a PR.
7. Never edit the issue you are implementing. If the requirement looks wrong
   or incomplete, propose the change in a comment on the issue for the owner
   to decide.
