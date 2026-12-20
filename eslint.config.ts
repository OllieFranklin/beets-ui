// Rule choices are explained in engineering/lint-rules.md.
import js from "@eslint/js";
import prettier from "eslint-config-prettier";
import vue from "eslint-plugin-vue";
import { defineConfig } from "eslint/config";
import globals from "globals";
import tseslint from "typescript-eslint";

export default defineConfig(
  {
    ignores: [
      // Build output, dependencies and test artifacts.
      "**/node_modules/",
      "frontend/dist/",
      "e2e/test-results/",
      "e2e/playwright-report/",
      // Claude Code worktrees: full checkouts of the repo, each checked in its own folder.
      ".claude/worktrees/",
      // Python package: linted by Ruff.
      "backend/",
      // Generated from openapi.json by `just gen-api`; checked by `just check-api`.
      // Excluded by exact path only.
      "frontend/src/api/schema.d.ts",
    ],
  },
  {
    // No inline configuration: every exception lives in this file, scoped by
    // file glob, with a comment giving the reason. With this setting, ESLint
    // ignores inline `eslint-*` comments and reports each one as a warning,
    // which fails `--max-warnings 0`.
    linterOptions: { noInlineConfig: true },
  },
  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  vue.configs["flat/recommended"],
  {
    files: ["**/*.ts", "**/*.vue"],
    languageOptions: {
      globals: globals.browser,
      parserOptions: {
        parser: tseslint.parser,
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
        extraFileExtensions: [".vue"],
      },
    },
    rules: {
      // No TypeScript directive suppressions.
      "@typescript-eslint/ban-ts-comment": [
        "error",
        { "ts-expect-error": true, "ts-ignore": true, "ts-nocheck": true, "ts-check": false },
      ],
      // eslint-plugin-vue applies `<!-- eslint-disable -->` template comments
      // itself and ignores `noInlineConfig`. Turned off, those comments have
      // no effect; check-suppressions.ts also rejects them.
      "vue/comment-directive": "off",

      // Exhaustive handling of discriminated unions.
      "@typescript-eslint/switch-exhaustiveness-check": [
        "error",
        { requireDefaultForNonUnion: true, considerDefaultExhaustiveForUnions: false },
      ],

      // Unsafe type assertions and implicit any leaks.
      "@typescript-eslint/consistent-type-assertions": [
        "error",
        { assertionStyle: "as", objectLiteralTypeAssertions: "never" },
      ],
      "@typescript-eslint/no-unsafe-type-assertion": "error",
      // Method shorthand in a type is checked bivariantly, even under
      // strictFunctionTypes; property syntax is checked soundly.
      "@typescript-eslint/method-signature-style": ["error", "property"],
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/strict-boolean-expressions": "error",
      "@typescript-eslint/require-array-sort-compare": ["error", { ignoreStringArrays: true }],
      eqeqeq: ["error", "always"],

      // Unfinished work goes in an issue and the PR description, not in code.
      "no-warning-comments": [
        "error",
        { terms: ["todo", "fixme", "xxx", "hack"], location: "anywhere" },
      ],
      // Stray debugging output (Ruff's T20 in Python).
      "no-console": "error",
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],

      // Vue: Composition API with <script setup> and TypeScript only.
      "vue/component-api-style": ["error", ["script-setup"]],
      "vue/block-lang": ["error", { script: { lang: "ts" } }],
      "vue/define-macros-order": "error",
      "vue/no-v-html": "error",
      "vue/no-v-text-v-html-on-component": "error",
      "vue/no-mutating-props": "error",
      "vue/no-side-effects-in-computed-properties": "error",
      "vue/no-async-in-computed-properties": "error",
      "vue/no-ref-object-reactivity-loss": "error",
      "vue/no-setup-props-reactivity-loss": "error",
      "vue/require-typed-ref": "error",
      "vue/no-unused-refs": "error",
      "vue/no-unused-properties": "error",
      "vue/no-unused-emit-declarations": "error",
      "vue/no-import-compiler-macros": "error",
      "vue/no-undef-components": "error",
    },
  },
  {
    // Tests are never skipped, focused or marked as expected to fail: each of
    // these hides a failing or unfinished test behind a passing run.
    files: ["**/*.test.ts", "e2e/tests/**/*.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector:
            "MemberExpression[property.name=/^(skip|skipIf|runIf|only|todo|fails|fail|fixme)$/]",
          message:
            "Do not skip, focus or expect-fail a test. Fix it, or remove it and open an issue.",
        },
      ],
    },
  },
  {
    // Command-line scripts report their result on the console.
    files: ["engineering/**/*.ts"],
    rules: { "no-console": "off" },
  },
  {
    files: ["eslint.config.ts", "frontend/vite.config.ts", "e2e/**/*.ts"],
    languageOptions: { globals: globals.node },
  },
  prettier,
);
