# Protected paths

These files define engineering policy, verification and the dependency surface.
Ordinary implementation work must not modify them. A change to any of them is a
policy change: it must be requested explicitly, justified in the pull request,
and reviewed by a code owner.

| Area                     | Paths                                                                                                                                                                                                                                                                                                                 |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Engineering policy       | `CONSTITUTION.md`, `AGENTS.md`, `engineering/`, `docs/decisions/`                                                                                                                                                                                                                                                     |
| CI and repository config | `.github/`                                                                                                                                                                                                                                                                                                            |
| Verification config      | `justfile`, `eslint.config.ts`, `tsconfig.base.json`, `tsconfig.json`, `frontend/tsconfig*.json`, `.prettierrc.json`, `.prettierignore`, `e2e/playwright.config.ts`, `e2e/tsconfig.json`, `[tool.ruff]`/`[tool.basedpyright]`/`[tool.pytest]` in `backend/pyproject.toml`, `frontend/vite.config.ts` (`test` section) |
| Toolchain and build      | `mise.toml`, `backend/.python-version`, `Dockerfile`, `compose.yaml`, `.dockerignore`                                                                                                                                                                                                                                 |
| Dependency manifests     | `package.json`, `frontend/package.json`, `e2e/package.json`, `pnpm-workspace.yaml`, `pnpm-lock.yaml`, `backend/pyproject.toml`, `backend/uv.lock`                                                                                                                                                                     |

`.github/CODEOWNERS` lists the same paths.

## What is and is not enforced

Repository files alone **do not** prevent changes to these paths. Enforcement
requires these GitHub settings, which must be configured manually by a
repository administrator:

1. A branch ruleset (or branch protection) on `main` that:
   - requires a pull request before merging, with at least one approval;
   - requires review from code owners;
   - dismisses stale approvals when new commits are pushed;
   - requires the `verify` status check to pass, with branches up to date;
   - blocks force pushes and deletion;
   - applies to administrators too (no bypass list), if you want the rules to
     bind everyone.
2. Settings → Actions → General: workflow permissions set to "Read repository
   contents" and "Allow GitHub Actions to create and approve pull requests"
   disabled.
3. Settings → Code security: enable Dependabot alerts, Dependabot security
   updates and secret scanning (with push protection).
4. Agents should run with credentials that cannot bypass the ruleset or
   administer the repository.

Until these are configured, protection of these paths relies on review
discipline only.
