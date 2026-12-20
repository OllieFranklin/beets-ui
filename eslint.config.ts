// Rule choices are explained in engineering/lint-rules.md.
import eslintComments from "@eslint-community/eslint-plugin-eslint-comments/configs";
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
      // Python package: linted by Ruff.
      "backend/",
      // Generated from openapi.json by `just gen-api`; checked by `just check-api`.
      // Excluded by exact path only.
      "frontend/src/api/schema.d.ts",
    ],
  },
  {
    linterOptions: {
      reportUnusedDisableDirectives: "error",
      reportUnusedInlineConfigs: "error",
    },
  },
  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  vue.configs["flat/recommended"],
  eslintComments.recommended,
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
      // Suppressions must be justified and narrow.
      "@eslint-community/eslint-comments/require-description": "error",
      "@eslint-community/eslint-comments/no-unlimited-disable": "error",
      "@typescript-eslint/ban-ts-comment": [
        "error",
        {
          "ts-expect-error": "allow-with-description",
          "ts-ignore": true,
          "ts-nocheck": true,
          "ts-check": false,
        },
      ],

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
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/strict-boolean-expressions": "error",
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
    files: ["eslint.config.ts", "frontend/vite.config.ts", "e2e/**/*.ts"],
    languageOptions: { globals: globals.node },
  },
  prettier,
);
