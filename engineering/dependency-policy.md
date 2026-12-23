# Dependency policy

Dependencies are part of the application's security and maintenance surface
(constitution §2, §3). Prefer, in order: not needing the capability, the
language or platform's built-ins, an existing approved dependency, and only then
a new dependency.

## Adding a dependency

A pull request that adds a direct dependency must state:

- the concrete requirement it serves, and why built-ins or existing
  dependencies are insufficient;
- whether it is a runtime dependency (shipped in the image) or development-only;
- its maintenance health (release activity, maintainers, downloads) and its
  transitive dependency count (`pnpm why`, `uv tree`);
- whether it needs install scripts (see below).

Runtime dependencies need a stronger justification than development tools.

## Upgrading

- Dependabot opens weekly update PRs with a 7-day cooldown
  (`.github/dependabot.yml`).
- Manual upgrades use the package manager (`pnpm update`, `uv lock --upgrade-package`),
  and the lockfile changes are committed in the same PR.
- `@playwright/test` (in `pnpm-lock.yaml`) and the Playwright image tag in
  `Dockerfile` must move together. A mismatch fails `just test-e2e` loudly.
- Toolchain versions (Node, pnpm, uv, just, Python, mise) are pinned as
  described in [toolchain.md](toolchain.md#version-pinning).

## Supply-chain controls

Dependencies, including transitive ones, run with developer, CI and
production privileges. Many malicious releases are caught and removed within
days of publication, which a release cooldown sits out. Install scripts run
arbitrary code at install time, so they are blocked. The controls are the
package managers' own, with no custom tooling:

| Control                                     | JavaScript (pnpm)                                                                  | Python (uv)                                                      |
| ------------------------------------------- | ---------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| Committed lockfile                          | `pnpm-lock.yaml`                                                                   | `backend/uv.lock`                                                |
| Locked install (CI, Docker, `just setup`)   | `--frozen-lockfile`                                                                | `--locked`                                                       |
| Release cooldown (7 days, incl. transitive) | `minimumReleaseAge` + `minimumReleaseAgeStrict`                                    | `exclude-newer = "7 days"`                                       |
| Install scripts                             | blocked unless listed in `allowBuilds`; `strictDepBuilds` fails on unreviewed ones | `no-build = true`: wheels only, dependency build code never runs |
| Provenance regression                       | `trustPolicy: no-downgrade`                                                        | not available                                                    |
| Exotic transitive sources (git, tarballs)   | `blockExoticSubdeps`                                                               | not configured; none in use                                      |
| Known-vulnerability scan (`just audit`)     | `pnpm audit`                                                                       | `uv audit` (OSV)                                                 |
| Automated updates                           | Dependabot `npm`                                                                   | Dependabot `uv`                                                  |

Docker base images are pinned by digest and updated by Dependabot. GitHub
Actions are pinned by commit SHA.

## Limitations

- A new release cannot be adopted for 7 days. An urgent security fix needs a
  documented, temporary exception (`minimumReleaseAgeExclude` or
  `exclude-newer-package`).
- `just audit`, and so `just verify`, needs network access. A newly published
  advisory can fail CI without any code change. This is intended.
- `uv audit` is a preview feature in uv 0.13; `just audit` opts in explicitly.

## Exceptions

Every exception lives in `pnpm-workspace.yaml`, `backend/pyproject.toml` or
`.github/dependabot.yml`, next to a comment that explains it and says when it
can be removed. Current exceptions:

- `openapi-typescript>typescript:peer` is widened to allow TypeScript 6.0.
- `js-beautify>glob` and `editorconfig>minimatch` are overridden to patched
  versions. This fixes moderate advisories on a development-only path.
- TypeScript is held at 6.0.x: Dependabot ignores 6.1 and later, because
  `typescript-eslint` 8.x supports only `<6.1` and the peer override above
  allows only `~6.0`. TypeScript 7 (the native port) is adopted once both are
  widened.
- Dependabot ignores `@playwright/test` and the Playwright image, which are
  bumped together by hand.
- `vue-demi`'s install script is declined in `allowBuilds` (`vue-demi: false`).
  `@tanstack/vue-query` depends on it. The script only switches its build
  between Vue 2 and Vue 3, and the published build is already Vue 3's.
  Remove the entry when nothing depends on `vue-demi`.
