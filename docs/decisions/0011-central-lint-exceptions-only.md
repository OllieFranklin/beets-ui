# 0011: Lint and type-check exceptions live only in protected configuration

- Status: accepted
- Date: 2026-12-20

## Context

Until now, a suppression was allowed anywhere in source as long as it carried
an explanation: `eslint-disable` with a description, `@ts-expect-error` with a
description, rule-scoped `# noqa` and `# pyright: ignore[rule]`. In the
worker/reviewer workflow (decisions 0008 and 0009), that meant only the
reviewer agent judged whether an inline suppression was justified. A change to
configuration, by contrast, is a protected path and needs the owner's review.
So the same exception got weaker review when written inline than when written
in config.

While reviewing the tools for issue #7, more ways to get past the checks
turned up, and each was confirmed by experiment:

- a nested `ruff.toml` turns off every Ruff rule for its subtree;
- ESLint 10 uses the nearest `eslint.config.*`, so a nested one replaces the
  root config;
- `eslint-suppressions.json` and `.basedpyright/baseline.json` silently
  suppress existing findings whenever they are present;
- vue-tsc honours `<!-- @vue-ignore -->`, `@vue-expect-error` and `@vue-skip`,
  and eslint-plugin-vue applies `<!-- eslint-disable -->` template comments
  even when ESLint's `noInlineConfig` is set;
- basedpyright honours `# pyright: ignore[...]` and file-level
  `# pyright: basic` with no setting to turn them off.

## Decision

- Source files contain no suppressions. Every exception lives in protected
  configuration, scoped by file glob or path, with a comment giving the reason.
- Each tool is made to ignore inline suppressions where it can: ESLint
  `noInlineConfig`, `vue/comment-directive` off, `ban-ts-comment` for every
  `@ts-` directive, Ruff `--ignore-noqa` in `just lint`, and basedpyright
  `enableTypeIgnoreComments = false`.
- Where a tool cannot be configured, `engineering/check-suppressions.ts`
  (run by `just check`) fails on the mechanism: `# pyright:` comments,
  vue-tsc and ESLint template comments, bulk suppression files, and tool
  config files outside the protected paths.
- `@eslint-community/eslint-plugin-eslint-comments` is removed. It only
  checked the quality of inline directives, which no longer exist (§8).
- Further rules close remaining escape hatches and ways of hiding unfinished
  work: `no-unsafe-type-assertion`, Vue `strictTemplates`, banned
  `typing.cast`, TODO/FIXME bans, and bans on skipped or expect-fail tests.
  `engineering/lint-rules.md` lists each, and every candidate rejected.

## Consequences

- "The checks passed" means the same on every PR: no exception exists that
  the owner has not reviewed.
- Exceptions are per file, not per line. One justified exception exempts the
  whole file (or glob) from that rule, so a later violation in the same file
  goes unflagged. Keep exception globs as narrow as the tool allows, and
  prefer restructuring code over adding an exception.
- Every exception needs the owner's review, because configuration is a
  protected path. That costs owner time and slows changes that genuinely need
  one. It is the point of the change, but it is a real cost.
- Ruff offers `--ignore-noqa` only on the command line, so editors still
  honour `# noqa`. The gate does not.
- `check-suppressions.ts` matches text, not syntax. A forbidden string inside a
  Python string literal or a script string in a `.vue` file also fails, and has
  to be rephrased.
- Adding a new tool config file (a new TypeScript project, say) means updating
  the allow-list in `check-suppressions.ts`, which is itself protected. This
  keeps config files and `protected-paths.md` in step.
