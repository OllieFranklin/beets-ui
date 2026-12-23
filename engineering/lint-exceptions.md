# Lint exceptions and suppressions

Where an exception to a lint or type rule may live, and how inline
suppressions are kept out of source files. Read this before adding an
exception to a rule, or changing `check-suppressions`. The rules themselves
are in [lint-rules.md](lint-rules.md).

Source files contain no suppressions. Every exception to a rule lives in the
protected configuration, scoped as narrowly as the tool allows (a file glob or
a path), with a comment giving the reason. Changing it needs the owner's
review.

Why: an inline suppression is reviewed only by the reviewer agent, while a
change to protected configuration also needs the owner
([agent-workflow.md](agent-workflow.md)). Allowing both would give the same
exception weaker review when written inline. With every exception in
configuration, "the checks passed" means the same on every PR: no exception
exists that the owner has not reviewed.

Each tool is made to ignore inline suppressions where it can. Where it cannot,
`check-suppressions` fails on the mechanism itself. Every route in the table
below was confirmed by experiment.

| Tool                           | Mechanism                                                                                                                       | Enforced by                                                  |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| ESLint, `.ts` and `<script>`   | `linterOptions.noInlineConfig`: inline `eslint-*` comments have no effect and each is reported as a warning                     | `eslint.config.ts`, `--max-warnings 0`                       |
| ESLint, `.vue` templates       | `vue/comment-directive` is off, so `<!-- eslint-* -->` has no effect                                                            | `eslint.config.ts`; the comment itself: `check-suppressions` |
| TypeScript                     | `@ts-expect-error`, `@ts-ignore` and `@ts-nocheck` are banned (`ban-ts-comment`)                                                | `eslint.config.ts`                                           |
| vue-tsc                        | `<!-- @vue-ignore -->`, `@vue-expect-error` and `@vue-skip` cannot be turned off by configuration                               | `check-suppressions`                                         |
| Ruff                           | `# noqa`, `# ruff: noqa` and `# ruff: disable[...]` have no effect: `just lint` passes `--ignore-noqa`, which has no config key | `justfile`                                                   |
| basedpyright                   | `# type: ignore` has no effect (`enableTypeIgnoreComments = false`)                                                             | `backend/pyproject.toml`                                     |
| basedpyright                   | `# pyright: ignore[...]` and file-level `# pyright: ...` comments cannot be turned off by configuration                         | `check-suppressions`                                         |
| ESLint, basedpyright           | bulk suppression files (`eslint-suppressions.json`, `.basedpyright/baseline.json`) are applied automatically when present       | `check-suppressions`                                         |
| Ruff, ESLint, pyright, pytest… | a config file elsewhere overrides the protected one for its subtree or takes precedence over it                                 | `check-suppressions`                                         |

`check-suppressions` is `engineering/check-suppressions.ts`, run by
`just check`. It lists tracked and untracked (not ignored) files and fails on

- any `# pyright:` comment in a `.py` or `.pyi` file;
- in a `.py` file, `collect_ignore`, `collect_ignore_glob`, `__test__`, the
  `pytest_ignore_collect` / `pytest_collection_modifyitems` hooks, or
  `skipTest` (Ruff cannot resolve `self.skipTest()`), all of which skip or
  stop collecting tests without a banned API;
- an HTML comment in a `.vue` file containing `@vue-ignore`,
  `@vue-expect-error`, `@vue-skip`, an `eslint` directive, or
  TODO/FIXME/XXX/HACK;
- `eslint-suppressions.json` or anything under `.basedpyright/`;
- a tool config file (ESLint, Ruff, pyright, pytest, TypeScript, Vite,
  Vitest, Playwright) at a path other than the protected ones it lists.

Costs and limitations:

- Exceptions are per file, not per line. One justified exception exempts the
  whole file (or glob) from that rule, so a later violation in the same file
  goes unflagged. Keep exception globs as narrow as the tool allows, and
  prefer restructuring code over adding an exception.
- Every exception needs the owner's review, which costs owner time and slows
  changes that genuinely need one. That is intended, but it is a real cost.
- `check-suppressions` matches text, not syntax, so a forbidden string inside
  a Python string literal or a script string in a `.vue` file also fails.
  Rephrase the string.
- Editors may still honour inline suppressions (for example Ruff in VS Code,
  because `--ignore-noqa` exists only on the command line). The gate does not.
- Adding a tool config file (a new TypeScript project, say) means updating
  the allow-list in `check-suppressions.ts`, which is itself protected. This
  keeps config files and [protected-paths.md](protected-paths.md) in step.

`@ts-expect-error` has no exception for type tests, because there are none.
Add a file-scoped exception when dedicated type tests exist (§7).
