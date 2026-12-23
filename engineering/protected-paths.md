# Protected paths

These files define engineering policy, verification and the dependency surface.
Ordinary implementation work must not modify them. A change to any of them is a
policy change: it must be requested explicitly, justified in the pull request,
and reviewed by a code owner.

| Area                     | Paths                                                                                                                                                                                                                                                                                                                 |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Engineering policy       | `CONSTITUTION.md`, `AGENTS.md`, `engineering/` (all engineering documentation, procedures and scripts), `.claude/settings.json`, `.claude/skills/`                                                                                                                                                                    |
| CI and repository config | `.github/`                                                                                                                                                                                                                                                                                                            |
| Verification config      | `justfile`, `eslint.config.ts`, `tsconfig.base.json`, `tsconfig.json`, `frontend/tsconfig*.json`, `.prettierrc.json`, `.prettierignore`, `e2e/playwright.config.ts`, `e2e/tsconfig.json`, `[tool.ruff]`/`[tool.basedpyright]`/`[tool.pytest]` in `backend/pyproject.toml`, `frontend/vite.config.ts` (`test` section) |
| Toolchain and build      | `mise.toml`, `backend/.python-version`, `Dockerfile`, `compose.yaml`, `compose.ci.yaml`, `.dockerignore`                                                                                                                                                                                                              |
| Dependency manifests     | `package.json`, `frontend/package.json`, `e2e/package.json`, `pnpm-workspace.yaml`, `pnpm-lock.yaml`, `backend/pyproject.toml`, `backend/uv.lock`                                                                                                                                                                     |

`.github/CODEOWNERS` lists the same paths, and `just check` fails until both
list the same ([the drift check](agent-instructions.md#the-drift-check)).

## What is and is not enforced

Repository files alone **do not** prevent changes to these paths. Enforcement
comes from GitHub settings that only an administrator can change. These were
configured on 2026-12-20:

1. A ruleset named `main`, active on the default branch. It:
   - requires a pull request with 2 approvals and code-owner review (the
     owner owns every path in `.github/CODEOWNERS`);
   - dismisses stale approvals when new commits are pushed;
   - requires approval of the most recent push;
   - requires conversation resolution;
   - requires the `verify` check, with branches up to date;
   - blocks deletion and force pushes, and requires linear history.

   The only bypass is "Repository admin, for pull requests only", so the
   owner can merge their own PRs. Nobody can push to `main` directly.

2. Merge settings: squash merging only, and head branches are deleted after
   merging.
3. Actions: workflow permissions are read-only, Actions cannot create or
   approve pull requests, and fork PR workflows from external contributors
   need approval.
4. Code security: Dependabot alerts, Dependabot security updates, and secret
   scanning with push protection.
5. The worker and the reviewer act as two machine users, each with write
   access and no admin rights. Their tokens have no `workflow` scope, so they
   cannot change `.github/workflows/`. Why, and how these settings combine
   into the review workflow: [agent-workflow.md](agent-workflow.md).

Settings 1 and 2 were verified through the API. Settings 3 and 4, and the
ruleset bypass list, are visible only to admins and were confirmed manually.
If any of them is changed, update this section.
