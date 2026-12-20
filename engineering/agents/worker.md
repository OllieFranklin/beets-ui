# Worker procedure

Read this before starting work as the worker. The rules in
[AGENTS.md](../../AGENTS.md) apply as well.

1. Check that the issue is endorsed, and start only if it is:
   `node engineering/agents/check-endorsement.ts <n>`. To change a
   requirement, propose the change in a comment, or edit the issue and tell
   the owner that it needs endorsing again. Do not start or continue work on an
   edited issue until the check reports it endorsed again.
2. Start a branch from the latest `origin/main`. Name it `<type>/<short-topic>`,
   where the type is one of `feat`, `fix`, `docs`, `chore`, `deps` or `ci`.
3. Run `just verify` before you open the PR or push more commits to it.
4. Open the PR with `gh pr create`. The description must
   - link the endorsed issue, or say that the owner stated the requirement in
     conversation;
   - say what was done and how it was verified;
   - say what was not done, and give any failing output;
   - list any protected paths touched.
5. Answer every review thread with a reply. Either name the commit that fixes
   the finding, or explain why you disagree. **Never resolve a review thread**;
   the reviewer who opened it resolves it.
6. After pushing fixes, request review again:
   `gh pr edit <n> --add-reviewer <reviewer account>`, with the reviewer's
   account from the roles table in `AGENTS.md`.
7. Never review, approve or merge a PR.
