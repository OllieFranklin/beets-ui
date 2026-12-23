# Compiler and lint configuration

Rules are chosen for the defect classes they prevent (constitution §1, §4).
We avoid speculative, application-specific restrictions until real features
show they are needed (§7). Configuration files are protected (see
[protected-paths.md](protected-paths.md)).

## Exceptions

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

## Python (Ruff + basedpyright)

basedpyright runs in `all` mode with `failOnWarnings`. This covers:

- strict inference;
- `reportAny` and `reportExplicitAny`, which ban unsafe `Any`;
- `reportUnreachable`, `reportUnused*` and `reportImplicitOverride`;
- missing-annotation checks.

Ruff rule families and what they catch:

| Family                                               | Defect class                                                                       |
| ---------------------------------------------------- | ---------------------------------------------------------------------------------- |
| F, E, W                                              | undefined names, unused imports/variables, syntax-level errors                     |
| B                                                    | mutable default arguments (B006), loop-variable closures, misc. footguns           |
| BLE, TRY                                             | blind `except`, swallowed or mis-raised exceptions                                 |
| ERA                                                  | commented-out code                                                                 |
| FIX                                                  | TODO/FIXME/XXX/HACK comments: unfinished work goes in an issue (§10)               |
| TID251                                               | banned APIs (below)                                                                |
| ISC001, ISC003, ISC004                               | a missing comma joining two strings; `+` between string literals                   |
| C901, PLR0911, PLR0912, PLR0915                      | functions too complex to follow, in `src/` ([backend.md](backend.md#file-length))  |
| PGH, RUF100                                          | blanket or unused suppressions (moot under `--ignore-noqa`, kept for editors)      |
| ANN                                                  | missing annotations                                                                |
| S                                                    | common security issues (bandit)                                                    |
| ASYNC                                                | blocking calls inside async code                                                   |
| FAST                                                 | FastAPI-specific mistakes                                                          |
| DTZ                                                  | naive datetimes                                                                    |
| ARG, FBT, SLF, A, N                                  | unused arguments, boolean traps, private access, shadowed builtins, naming         |
| UP, SIM, C4, PIE, RET, PTH, PLE, PLW, T20, TC, I, PT | modern idioms, simplification, pathlib, stray prints, import hygiene, pytest style |

Banned APIs (`TID251`), each with a message naming the alternative:

- `typing.cast` and `typing_extensions.cast`: an unchecked assertion. Narrow
  with `isinstance` or a `TypeGuard`, validate with Pydantic, or fix the API's
  types. basedpyright's `reportInvalidCast` only catches impossible casts.
- `typing.no_type_check` and `typing_extensions.no_type_check`: turns off
  checking for a function.
- Skipping or expecting failure: `pytest.skip`, `pytest.importorskip`,
  `pytest.xfail`, `pytest.mark.skip`, `pytest.mark.skipif`,
  `pytest.mark.xfail`, and the `unittest` APIs pytest also honours (`skip`,
  `skipIf`, `skipUnless`, `SkipTest`, `expectedFailure`), banned under both
  `unittest` and `unittest.case`, where they are defined. Each hides a
  failing or unfinished test behind a passing run.
- `_pytest`, pytest's private package: its `outcomes` and `skipping` modules
  define the same skip and xfail APIs, and test code has no reason to import
  it.

`check-suppressions` covers the routes that need no API call.

Intentional exclusions:

- `reportUnusedCallResult` (basedpyright) flags every discarded return value,
  including idiomatic calls. It produces noise rather than catching a defect
  class we observe. Where a write's return value is discarded on purpose, we
  assign it to `_`.
- `S101` (assert) is allowed in `tests/` only, because it is the pytest idiom.
- `S603` (subprocess) is allowed in two test files, whose fixed commands no
  untrusted input reaches. `tests/test_beets_isolation.py` runs scripts in a
  fresh interpreter, the only way to show that Beets' lazily read global
  configuration ignores the environment. `tests/permissions.py` runs `icacls`
  by absolute path to make a folder unreadable or read-only on Windows, which
  ignores POSIX modes.
- `reportImplicitStringConcatenation` (basedpyright) flags the idiom for a
  long string: literals side by side in parentheses. `ISC001` and `ISC004`
  catch what it was for, a missing comma between strings.
- The complexity rules are off in `tests/`, which have a file-length limit
  instead ([backend.md](backend.md#file-length)).
- `PLC`, the rest of `PLR`, and `D` are style, not correctness. `PLR0913`
  would flag a helper that mirrors `socket.getaddrinfo`'s arguments, and
  `PLR2004` every HTTP status code in the tests.

## TypeScript

The compiler settings in `tsconfig.base.json` are shared by frontend, e2e and
root tooling:

- `strict`;
- `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes`;
- `noImplicitReturns`, `noFallthroughCasesInSwitch` and `noImplicitOverride`;
- `noPropertyAccessFromIndexSignature`;
- `noUnusedLocals` and `noUnusedParameters`;
- `allowUnreachableCode: false`;
- `skipLibCheck: false`, so declaration files are checked too, including our
  own hand-written ones. Exceptions:
  - `frontend/tsconfig.node.json`, whose only file is `vite.config.ts`. Vue's
    own declaration files need the DOM library, which that project does not
    load.
  - `frontend/tsconfig.app.json`. Vue Router 5's own declaration files fail
    under `exactOptionalPropertyTypes` (a group record declares
    `name?: undefined` over a base with `name?: RecordName`), in every 5.x
    release checked up to 5.7.6. Our code is still checked against those
    types, and `no-unsafe-*` still catches any `any` they leak into it. What
    is lost is the compiler's check of our own `.d.ts` files there, today only
    `vue-shim.d.ts`, which ESLint still lints. Remove the exception when Vue
    Router's types pass.

`noUncheckedSideEffectImports` is on by default in TypeScript 6.

ESLint uses `typescript-eslint`'s `strictTypeChecked`. That covers `no-explicit-any`,
the `no-unsafe-*` family, `no-floating-promises`, `no-misused-promises`,
`no-non-null-assertion`, `no-unnecessary-condition` and `restrict-template-expressions`.
We add:

- `switch-exhaustiveness-check`: discriminated unions must be handled
  exhaustively, and `default` does not count as exhaustive.
- `consistent-type-assertions` with `objectLiteralTypeAssertions: never`, to
  stop object literals being asserted into a type.
- `strict-boolean-expressions`, to prevent truthiness bugs with `0`, `""` and
  nullable values.
- `consistent-type-imports`, which keeps imports correct under `verbatimModuleSyntax`.
- `no-unsafe-type-assertion`: an `as` that narrows to a type the value is not
  known to have (for example `JSON.parse(text) as Health`) is an error. Narrow
  with a type guard or validate instead.
- `method-signature-style: property`. TypeScript checks method shorthand
  (`f(x: T): void`) bivariantly even under `strictFunctionTypes`, which lets an
  unsound assignment through; property syntax (`f: (x: T) => void`) is
  checked soundly.
- `require-array-sort-compare` (string arrays exempt): `sort()` without a
  comparator sorts numbers as strings.
- `eqeqeq`: no coercing `==` comparisons.
- `no-warning-comments` (TODO, FIXME, XXX, HACK, anywhere in a comment):
  unfinished work goes in an issue and the PR description (§10).
- `no-console`: stray debugging output, like Ruff's `T20`. Exception:
  `engineering/**/*.ts`, command-line scripts that report on the console.

In test files (`**/*.test.ts`, `e2e/tests/**`), `no-restricted-syntax` bans
`.skip`, `.skipIf`, `.runIf`, `.only`, `.todo`, `.fails`, `.fail` and
`.fixme` (Vitest and Playwright). Each hides a failing or unfinished test, or
the rest of the suite, behind a passing run.

Prettier is the formatter. `eslint-config-prettier` turns off rules that
conflict with it.

## Vue

`eslint-plugin-vue` `flat/recommended`, plus these additions:

| Rule                                                                        | Why                                                                  |
| --------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| `component-api-style: script-setup`, `block-lang: ts`                       | one component style: Composition API with `<script setup lang="ts">` |
| `no-mutating-props`                                                         | one-way data flow                                                    |
| `no-side-effects-in-computed-properties`, `no-async-in-computed-properties` | computed values stay pure and synchronous                            |
| `no-ref-object-reactivity-loss`, `no-setup-props-reactivity-loss`           | common reactivity mistakes                                           |
| `require-typed-ref`                                                         | no implicitly `any`-typed refs                                       |
| `no-v-html`, `no-v-text-v-html-on-component`                                | no unsafe HTML rendering (XSS)                                       |
| `no-import-compiler-macros`, `no-undef-components`                          | explicit imports, no hidden auto-imports                             |
| `no-unused-refs`, `no-unused-properties`, `no-unused-emit-declarations`     | dead code                                                            |

vue-tsc runs with `strictTemplates` (unknown props, events, components and
directives, and wrongly typed `v-model`, are type errors) and
`strictCssModules` (unknown CSS module classes), set in
`frontend/tsconfig.app.json`. `data-*` attributes are allowed only as listed
in `dataAttributes`: `data-testid`, used as a test selector, and `data-index`,
which TanStack Virtual reads to measure a drawn row in the kit's `Table`.

`vue/multi-word-component-names` is off in `frontend/src/pages/` and
`frontend/src/components/ui/`. The rule keeps a component's name from
clashing with an HTML element added later. A page's name is its file name,
which is its URL, and the kit's names (`Page`, `Text`…) are fixed by the kit.
Both are used only through an explicit import, which Vue resolves before any
HTML element. Other components still need multi-word names.

Deliberately not yet restricted: state management patterns and module
boundaries. These wait for real features (§7).

## Frontend styling

The rules that keep pages to the kit and the kit to the design tokens, and the
defects each prevents, are in [frontend.md](frontend.md#rules); the
accessibility rules are in [accessibility.md](accessibility.md).

## End-to-end tests

`eslint-plugin-playwright` checks `e2e/tests/`: its recommended rules as
errors, plus opt-in rules for locating elements as a user does, tests that
end without an assertion, commented-out tests, magic timeouts, stricter
matchers and one way to write a title. They catch tests that can't fail (an
assertion without `await`) and flaky ones (fixed waits, `networkidle`). Left
off: rules that impose one test structure (`require-top-level-describe`,
`no-hooks`, `require-tags`, `max-expects`) or need per-project lists.

## Considered and rejected

Candidates from the review for issue #7 that were not adopted, and why.

| Candidate                                                                    | Reason                                                                                                                                                  |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `no-floating-promises` with `ignoreVoid: false`                              | `void` is an explicit, searchable marker. Banning it tends to produce `.catch(() => {})`, which hides errors (§10).                                     |
| Narrowing the `_`-prefix ignore patterns for unused variables (ESLint, Ruff) | Same reasoning as `void`: the prefix is an explicit, searchable marker of intent. Removing it pushes towards workarounds that are harder to spot.       |
| `consistent-type-assertions` with `assertionStyle: "never"`                  | Would also ban `as const` and safe upcasts. `no-unsafe-type-assertion` already rejects the unsafe ones.                                                 |
| `explicit-function-return-type`, `explicit-module-boundary-types`            | Style. Inferred return types are still fully checked.                                                                                                   |
| `erasableSyntaxOnly` for the frontend                                        | Bans enums, namespaces and parameter properties. That is a language-subset preference, not a defect class or an escape hatch.                           |
| `skipLibCheck: false` in `frontend/tsconfig.node.json`                       | 122 errors, all in Vue's own declaration files, which need the DOM library that project does not load. The project has no declaration files of its own. |
| vue-tsc `fallthroughAttributes`, `inferTemplateDollar*`                      | They make inference of `$attrs`, `$refs`, `$slots` and `$el` more precise, at some cost in speed. No component uses these yet (§7).                     |
| `vue/no-undef-properties`                                                    | vue-tsc with `strictTemplates` already rejects undefined template references.                                                                           |
| An ESLint rule for TODO in Vue template comments                             | None exists without a new dependency (`no-warning-comments` reads script comments only). `check-suppressions` covers template comments.                 |
| Ruff `TD`                                                                    | Enforces the format of TODO comments; `FIX` bans them outright.                                                                                         |
| Ruff `TID252`, `TID253`                                                      | Import style and module-level import bans; not escape hatches. Only `TID251` is selected.                                                               |
| Banning `# type: ignore` in `check-suppressions`                             | It already has no effect (`enableTypeIgnoreComments = false`), so a finding under it still fails.                                                       |
| Formatter escapes (`// prettier-ignore`, `.prettierignore`, `# fmt: off`)    | They affect formatting only, not correctness. Style rules are out of scope (§7).                                                                        |

## Generated code

`openapi.json` and `frontend/src/api/schema.d.ts` are generated by
`just gen-api`, and `just check-api` checks that they are current. They are
excluded from Prettier, and the schema is excluded from ESLint, by exact path
only. They are still type-checked.

`frontend/src/typed-router.d.ts` is generated by Vue Router's Vite plugin, and
`frontend/src/typed-router.test.ts` checks that it is current
([frontend.md](frontend.md#routing)). It starts with its own
`eslint-disable`, `prettier-ignore` and `@ts-nocheck` comments, which the
generator always writes, so it is excluded from ESLint and Prettier by exact
path, like any other generated code.

## Known tooling workarounds

- `typescript-eslint`'s TypeScript program cannot resolve `.vue` imports from
  `.ts` files. `frontend/src/vue-shim.d.ts` declares them as `Component` for
  ESLint only. vue-tsc resolves the real component types first; this was
  verified with a deliberate prop-type mismatch.
- ESLint loads `eslint.config.ts` through Node's built-in type stripping
  (`--flag unstable_native_nodejs_ts_config`) rather than adding `jiti`.
- The root `tsconfig.json` and `engineering/tsconfig.json` still set
  `skipLibCheck: true`, overriding the shared setting. Issue #7 did not
  authorise changes to them; removing the line from each makes them follow
  `tsconfig.base.json`.
- TypeScript is held at 6.0.x for the lint toolchain; see
  [dependency-policy.md](dependency-policy.md#exceptions).
