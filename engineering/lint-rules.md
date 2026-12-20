# Compiler and lint configuration

Rules are chosen for the defect classes they prevent (constitution §1, §4).
We avoid speculative, application-specific restrictions until real features
show they are needed (§7). Configuration files are protected (see
`protected-paths.md`).

## Suppressions

- Python: `# type: ignore` is disabled (`enableTypeIgnoreComments = false`).
  Only rule-scoped `# pyright: ignore[rule]` comments work, and unnecessary
  ones are errors. Ruff's `PGH` bans blanket `noqa`, and `RUF100` flags unused
  `noqa` comments.
- TypeScript: `@ts-ignore` and `@ts-nocheck` are banned. `@ts-expect-error`
  needs a description.
- ESLint: every `eslint-disable` comment needs a description
  (`eslint-comments/require-description`). Unlimited disables are banned, and
  unused directives are errors.
- Every suppression should explain why the rule is wrong in that specific case.
  Never suppress a rule to make a change pass.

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
| PGH, RUF100                                          | blanket or unused suppressions                                                     |
| ANN                                                  | missing annotations                                                                |
| S                                                    | common security issues (bandit)                                                    |
| ASYNC                                                | blocking calls inside async code                                                   |
| FAST                                                 | FastAPI-specific mistakes                                                          |
| DTZ                                                  | naive datetimes                                                                    |
| ARG, FBT, SLF, A, N                                  | unused arguments, boolean traps, private access, shadowed builtins, naming         |
| UP, SIM, C4, PIE, RET, PTH, PLE, PLW, T20, TC, I, PT | modern idioms, simplification, pathlib, stray prints, import hygiene, pytest style |

Intentional exclusions:

- `reportUnusedCallResult` (basedpyright) flags every discarded return value,
  including idiomatic calls. It produces noise rather than catching a defect
  class we observe. Where a write's return value is discarded on purpose, we
  assign it to `_`.
- `S101` (assert) is allowed in `tests/` only, because it is the pytest idiom.
- Pylint conventions and refactoring families (`PLC`, `PLR`), docstring rules
  (`D`) and complexity limits are not enabled. They are style or architecture
  preferences, not correctness checks. Reconsider them when real code shows a
  need.

## TypeScript

The compiler settings in `tsconfig.base.json` are shared by frontend, e2e and
root tooling:

- `strict`;
- `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes`;
- `noImplicitReturns`, `noFallthroughCasesInSwitch` and `noImplicitOverride`;
- `noPropertyAccessFromIndexSignature`;
- `noUnusedLocals` and `noUnusedParameters`;
- `allowUnreachableCode: false`.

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

Deliberately not yet restricted: state management patterns, component
architecture and module boundaries. These wait for real features (§7).

## Generated code

`openapi.json` and `frontend/src/api/schema.d.ts` are generated by
`just gen-api`, and `just check-api` checks that they are current. They are
excluded from Prettier, and the schema is excluded from ESLint, by exact path
only. They are still type-checked.

## Known tooling workarounds

- `typescript-eslint`'s TypeScript program cannot resolve `.vue` imports from
  `.ts` files. `frontend/src/vue-shim.d.ts` declares them as `Component` for
  ESLint only. vue-tsc resolves the real component types first; this was
  verified with a deliberate prop-type mismatch.
- ESLint loads `eslint.config.ts` through Node's built-in type stripping
  (`--flag unstable_native_nodejs_ts_config`) rather than adding `jiti`.
- TypeScript is pinned to 6.0.x because `typescript-eslint` 8.x supports
  `<6.1`. TypeScript 7 (the native port) is not yet supported by the lint
  toolchain.
