# 0006: Dependency supply-chain controls

- Status: accepted
- Date: 2026-12-20

## Context

Dependencies, including transitive ones, run with developer, CI and production
privileges. Many malicious releases are caught and removed within days. Install
scripts run arbitrary code at install time.

## Decision

Use the package managers' native controls and no custom tooling:

- committed lockfiles, with locked installs everywhere;
- a 7-day release cooldown, applied to transitive dependencies too (pnpm
  `minimumReleaseAge` in strict mode, uv `exclude-newer = "7 days"`, Dependabot
  `cooldown`);
- install scripts blocked by default (pnpm `strictDepBuilds` with an empty
  `allowBuilds`; uv `no-build`, so wheels only);
- pnpm `trustPolicy: no-downgrade` and `blockExoticSubdeps`;
- a vulnerability scan with `pnpm audit` and `uv audit` (OSV) in `just verify`;
- Docker images pinned by digest and Actions pinned by commit SHA;
- weekly Dependabot updates.

The full policy and current exceptions are in `engineering/dependency-policy.md`.

## Consequences

- New releases cannot be adopted for 7 days. Urgent security fixes need a
  documented, temporary exception (`minimumReleaseAgeExclude` or
  `exclude-newer-package`).
- `just audit` and therefore `just verify` need network access. A newly
  published advisory can fail CI without any code change. This is intended.
- `uv audit` is a preview feature in uv 0.13.
