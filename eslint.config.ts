// Rule choices are explained in engineering/lint-rules.md.
import js from "@eslint/js";
import prettier from "eslint-config-prettier";
import betterTailwindcss from "eslint-plugin-better-tailwindcss";
import playwright from "eslint-plugin-playwright";
import vue from "eslint-plugin-vue";
import vuejsAccessibility from "eslint-plugin-vuejs-accessibility";
import { defineConfig } from "eslint/config";
import globals from "globals";
import tseslint from "typescript-eslint";

// The frontend's styling bans, shared by the "everywhere" and "outside the kit"
// blocks below: a later block's options replace an earlier block's.
const styleMessage = "Style with token classes in the kit, not with inline styles.";
const classMessage = "Only the kit in components/ui/ takes classes. Use or add a kit component.";
const styleAttribute = [{ key: "style", message: styleMessage }];
const styleBinding = [{ argument: "style", message: styleMessage }];
const classAttribute = [{ key: "class", message: classMessage }];
const classBinding = [{ argument: "class", message: classMessage }];
// `v-bind="{ class: … }"` passes classes and styles that no rule sees.
const objectBinding = [
  { argument: null, message: "Bind each attribute by name, so the class and style rules see it." },
];

// A template's `:class` value may name only `…Classes` variables, whose
// strings better-tailwindcss checks. Any other name is reported, except where
// it only chooses: an index, a call's arguments, a condition, the left side
// of `&&`, or an object's value (`{ 'font-bold': on }`). Tested in
// frontend/src/kit-rules.test.ts.
const classValue = "VAttribute[directive=true][key.name.name='bind'][key.argument.name='class']";
const choosingPositions = [
  "MemberExpression[computed=true] > .property",
  "MemberExpression[computed=true] > .property *",
  "MemberExpression[computed=false] > Identifier.property",
  "CallExpression > .arguments",
  "CallExpression > .arguments *",
  "ConditionalExpression > .test",
  "ConditionalExpression > .test *",
  "LogicalExpression[operator='&&'] > .left",
  "LogicalExpression[operator='&&'] > .left *",
  "Property[computed=false] > Identifier.key",
  "Property > .value",
  "Property > .value *",
].join(", ");
const uncheckedClassSources = [
  {
    selector: `${classValue} Identifier[name!=/Classes$/]:not(${choosingPositions})`,
    message: "Bind classes from a literal or a `…Classes` variable, whose strings lint checks.",
  },
  {
    // `:[name]="…"` could be `class` or `style`, which no attribute rule sees.
    selector:
      "VAttribute[directive=true][key.name.name='bind'] > VDirectiveKey > VExpressionContainer.argument",
    message: "Bind each attribute by a fixed name, so the class and style rules see it.",
  },
];

// A `…Classes` variable holds only what better-tailwindcss checks: a string,
// an object, or an arrow function returning them. Not a call such as
// `computed(…)`, whose function the plugin doesn't look into, and not another
// variable. `satisfies` and `as` are looked through.
const checkedClassValue = "Literal, TemplateLiteral, ObjectExpression, ArrowFunctionExpression";
const classVariable = "VariableDeclarator[id.name=/Classes$/]";
const uncheckedClassVariables = [
  `${classVariable} > .init:not(${checkedClassValue}, TSSatisfiesExpression, TSAsExpression)`,
  `${classVariable} > TSSatisfiesExpression.init > .expression:not(${checkedClassValue})`,
  `${classVariable} > TSAsExpression.init > .expression:not(${checkedClassValue})`,
].map((selector) => ({
  selector,
  message:
    "Make a `…Classes` variable a string, an object or an arrow function, so lint checks its classes.",
}));

// Render functions create elements, classes and styles that no template rule
// sees. Shared by the two blocks that set no-restricted-imports below.
const renderFunctionImports = {
  name: "vue",
  importNames: ["h", "createVNode", "render"],
  message: "Build elements in templates, from the kit.",
};

// Components never call the API: each endpoint has one composable in
// src/queries/, which owns its query key (engineering/server-state.md).
const apiMessage = "Call the API only from a composable in src/queries/.";
const apiImports = {
  paths: [renderFunctionImports, { name: "openapi-fetch", message: apiMessage }],
  patterns: [{ group: ["**/api/client"], message: apiMessage }],
};

// Only the kit builds on Reka UI's parts and the router's link, so pages get
// the kit's styling and accessibility with them.
const kitOnlyImports = [
  { name: "reka-ui", message: "Only the kit uses Reka UI. Use or add a kit component." },
  {
    name: "vue-router",
    importNames: ["RouterLink"],
    message: "Use the kit's Link.",
  },
];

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
      // Generated by Vue Router's Vite plugin from src/pages/, with its own
      // eslint-disable and @ts-nocheck comments; checked by
      // frontend/src/typed-router.test.ts. Excluded by exact path only.
      "frontend/src/typed-router.d.ts",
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

      // Discriminated unions are handled exhaustively; a default branch does
      // not count.
      "@typescript-eslint/switch-exhaustiveness-check": [
        "error",
        { requireDefaultForNonUnion: true, considerDefaultExhaustiveForUnions: false },
      ],

      // No object literal asserted into a type, and no `as` that narrows to a
      // type the value is not known to have (`JSON.parse(text) as Health`):
      // narrow with a type guard or validate instead.
      "@typescript-eslint/consistent-type-assertions": [
        "error",
        { assertionStyle: "as", objectLiteralTypeAssertions: "never" },
      ],
      "@typescript-eslint/no-unsafe-type-assertion": "error",
      // Method shorthand in a type is checked bivariantly, even under
      // strictFunctionTypes; property syntax is checked soundly.
      "@typescript-eslint/method-signature-style": ["error", "property"],
      // Keeps imports correct under verbatimModuleSyntax.
      "@typescript-eslint/consistent-type-imports": "error",
      // Truthiness bugs with 0, "" and nullable values.
      "@typescript-eslint/strict-boolean-expressions": "error",
      // sort() without a comparator sorts numbers as strings.
      "@typescript-eslint/require-array-sort-compare": ["error", { ignoreStringArrays: true }],
      // No coercing == comparisons.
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
      // defineProps and defineEmits open <script setup>, in that order, so
      // every component reads the same way.
      "vue/define-macros-order": "error",
      // No unsafe HTML rendering (XSS).
      "vue/no-v-html": "error",
      "vue/no-v-text-v-html-on-component": "error",
      // One-way data flow.
      "vue/no-mutating-props": "error",
      // Computed values stay pure and synchronous.
      "vue/no-side-effects-in-computed-properties": "error",
      "vue/no-async-in-computed-properties": "error",
      // Common reactivity mistakes.
      "vue/no-ref-object-reactivity-loss": "error",
      "vue/no-setup-props-reactivity-loss": "error",
      // No implicitly any-typed refs.
      "vue/require-typed-ref": "error",
      // Dead code.
      "vue/no-unused-refs": "error",
      "vue/no-unused-properties": "error",
      "vue/no-unused-emit-declarations": "error",
      // Explicit imports, no hidden auto-imports.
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
    // The frontend is styled only through the tokens in theme.css, and only
    // the kit in components/ui/ may style anything. Rationale and the defects
    // each rule prevents: engineering/kit-rules.md.
    files: ["frontend/src/**/*.ts", "frontend/src/**/*.vue"],
    plugins: { "better-tailwindcss": betterTailwindcss },
    settings: {
      "better-tailwindcss": {
        // Tailwind is installed in the frontend package, not at the root.
        cwd: "frontend",
        entryPoint: "src/theme.css",
        // Besides templates, class strings are checked in any variable whose
        // name ends in `Classes`: the kit's variant maps, and functions or
        // computed values that return a class.
        selectors: {
          extends: [
            {
              kind: "variable",
              name: "^.*Classes$",
              match: [
                { type: "strings" },
                { type: "objectValues" },
                {
                  type: "anonymousFunctionReturn",
                  match: [{ type: "strings" }, { type: "objectValues" }],
                },
              ],
            },
          ],
        },
      },
    },
    rules: {
      // Only classes that the tokens or Tailwind's own utilities define.
      "better-tailwindcss/no-unknown-classes": "error",
      // A class built from pieces (`w-${size}`) is never seen whole, so it
      // is neither checked nor generated.
      "better-tailwindcss/no-concatenated-classes": "error",
      // Two classes that set the same property: which wins depends on CSS
      // order, not on the order written.
      "better-tailwindcss/no-conflicting-classes": "error",
      "better-tailwindcss/no-duplicate-classes": "error",
      "better-tailwindcss/no-deprecated-classes": "error",
      // One way to write a class list, so that screens written by different
      // agents read alike and diffs show only real changes. All fixed by
      // `just format`.
      "better-tailwindcss/enforce-consistent-class-order": "error",
      "better-tailwindcss/enforce-consistent-variant-order": "error",
      "better-tailwindcss/no-unnecessary-whitespace": "error",
      "better-tailwindcss/enforce-shorthand-classes": "error",
      "better-tailwindcss/enforce-canonical-classes": "error",
      // Arbitrary values (`p-[13px]`) and CSS-variable values (`p-(--x)`)
      // are generated whatever the theme says, so they are banned here.
      "better-tailwindcss/no-restricted-classes": [
        "error",
        {
          restrict: [
            {
              pattern: String.raw`\[`,
              message: "Arbitrary values bypass the tokens in theme.css. Use a token class.",
            },
            {
              pattern: String.raw`\(`,
              message: "CSS-variable values bypass the tokens in theme.css. Use a token class.",
            },
            {
              pattern: "!",
              message: "Important (`p-md!`) overrides other classes. Change the kit instead.",
            },
          ],
        },
      ],
      "vue/no-restricted-block": [
        "error",
        { element: "style", message: "Style with token classes in the kit, not with CSS." },
      ],
      "vue/no-restricted-static-attribute": ["error", ...styleAttribute],
      "vue/no-restricted-v-bind": ["error", ...styleBinding, ...objectBinding],
      // A class bound in a template comes from a literal or a `…Classes`
      // variable, never from a function or another variable, whose strings
      // the class rules above can't see.
      "vue/no-restricted-syntax": ["error", ...uncheckedClassSources],
      // Render functions create elements, classes and styles that no
      // template rule sees.
      "no-restricted-imports": ["error", { paths: [renderFunctionImports] }],
      // Every prop is a TypeScript type, so a style prop can be a union of
      // token names; a runtime declaration (`gap: String`) takes any string.
      "vue/define-props-declaration": ["error", "type-based"],
      // Slots are declared with defineSlots, so their use is type-checked.
      "vue/require-explicit-slots": "error",
      "vue/no-deprecated-html-elements": "error",
    },
  },
  {
    // Accessibility mistakes in templates: a control a screen reader can't
    // name, something clickable that a keyboard can't reach, invalid ARIA.
    // The plugin's recommended rules, all errors; none is left off. Only its
    // rules are taken: its config would also replace the parser settings.
    // Rationale: engineering/accessibility.md.
    files: ["frontend/src/**/*.vue"],
    plugins: { "vuejs-accessibility": vuejsAccessibility },
    rules: vuejsAccessibility.configs.recommended.rules,
  },
  {
    // The kit's Table is a virtual list: it places its rows at pixel offsets
    // that the virtualizer computes while the page scrolls, which no token can
    // express. So it alone may bind `style`. A static style attribute, and a
    // style bound anywhere else, stay banned. Review checks that it binds only
    // the virtualizer's numbers (engineering/kit-rules.md#limits).
    files: ["frontend/src/components/ui/Table.vue"],
    rules: { "vue/no-restricted-v-bind": ["error", ...objectBinding] },
  },
  {
    // Server state goes through TanStack Query, in one composable per
    // endpoint in src/queries/. Anywhere else, the API client and fetch are
    // out of reach. src/api/ is the client itself.
    files: ["frontend/src/**/*.ts", "frontend/src/**/*.vue"],
    ignores: ["frontend/src/queries/**", "frontend/src/api/**"],
    rules: {
      "no-restricted-imports": ["error", apiImports],
      "no-restricted-globals": ["error", { name: "fetch", message: apiMessage }],
      "no-restricted-properties": [
        "error",
        { object: "globalThis", property: "fetch", message: apiMessage },
        { object: "window", property: "fetch", message: apiMessage },
        { object: "self", property: "fetch", message: apiMessage },
      ],
    },
  },
  {
    // better-tailwindcss checks `…Classes` variables only as written (see
    // uncheckedClassVariables), and not a function declaration of that name. Test files keep their own
    // no-restricted-syntax rule (above), so they are left out here.
    files: ["frontend/src/**/*.ts", "frontend/src/**/*.vue"],
    ignores: ["**/*.test.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        ...uncheckedClassVariables,
        {
          selector: "FunctionDeclaration[id.name=/Classes$/]",
          message:
            "Write a `…Classes` function as `const xClasses = (…) => …`, so lint checks the classes it returns.",
        },
      ],
    },
  },
  {
    // Multi-word names keep a component from clashing with a future HTML
    // element. A page's name is its file name, which is its URL, and the kit's
    // names are fixed by the kit. Both are only ever used through an explicit
    // import, which Vue resolves before any HTML element.
    files: ["frontend/src/pages/**/*.vue", "frontend/src/components/ui/**/*.vue"],
    rules: { "vue/multi-word-component-names": "off" },
  },
  {
    // Outside the kit, pages are built only from kit components: no classes,
    // and no raw element that a kit component wraps.
    files: ["frontend/src/**/*.vue"],
    ignores: ["frontend/src/components/ui/**"],
    rules: {
      "vue/no-restricted-static-attribute": ["error", ...styleAttribute, ...classAttribute],
      "vue/no-restricted-v-bind": ["error", ...styleBinding, ...objectBinding, ...classBinding],
      "vue/no-restricted-html-elements": [
        "error",
        {
          element: ["h1", "h2", "h3", "h4", "h5", "h6"],
          message: "Use the kit's Heading.",
        },
        { element: ["p"], message: "Use the kit's Text." },
        { element: ["main"], message: "Use the kit's Page." },
        { element: ["header"], message: "Use the kit's SiteHeader." },
        { element: ["button"], message: "Use the kit's Button." },
        { element: ["input", "label"], message: "Use the kit's TextField." },
        { element: ["a"], message: "Use the kit's Link." },
        { element: ["details", "summary"], message: "Use the kit's Disclosure." },
        {
          element: ["table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td"],
          message: "Use the kit's Table.",
        },
        {
          element: ["component"],
          message: "A dynamic component can render any raw element. Use the kit.",
        },
      ],
    },
  },
  {
    // Pages and the app's own components can't import Reka UI or the router's
    // link either. This block narrows the API block above, so it repeats the
    // API bans: a later block's options replace an earlier one's.
    files: ["frontend/src/**/*.ts", "frontend/src/**/*.vue"],
    ignores: ["frontend/src/components/ui/**", "frontend/src/queries/**", "frontend/src/api/**"],
    rules: {
      "no-restricted-imports": [
        "error",
        { ...apiImports, paths: [...apiImports.paths, ...kitOnlyImports] },
      ],
    },
  },
  {
    // End-to-end tests: the plugin's recommended rules, all as errors, plus
    // the opt-in ones below. Rationale: engineering/lint-rules.md#end-to-end-tests.
    files: ["e2e/tests/**/*.ts"],
    ...playwright.configs["flat/recommended"],
    rules: {
      ...Object.fromEntries(
        Object.keys(playwright.configs["flat/recommended"].rules ?? {})
          .filter((rule) => rule.startsWith("playwright/"))
          .map((rule) => [rule, "error"]),
      ),
      // Find elements the way a user does, through roles, labels and text.
      "playwright/no-raw-locators": "error",
      "playwright/prefer-native-locators": "error",
      // A test that ends with an action, not an assertion, checks nothing
      // about that action.
      "playwright/prefer-ending-with-an-expect": "error",
      "playwright/no-commented-out-tests": "error",
      "playwright/no-magic-timeouts": "error",
      // Stricter and clearer assertions: these give better failure messages,
      // and toStrictEqual also compares undefined properties and types.
      "playwright/prefer-strict-equal": "error",
      "playwright/prefer-to-be": "error",
      "playwright/prefer-to-contain": "error",
      "playwright/prefer-comparison-matcher": "error",
      "playwright/prefer-equality-matcher": "error",
      // One way to write a title.
      "playwright/prefer-lowercase-title": "error",
      "playwright/no-template-literal-title": "error",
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
