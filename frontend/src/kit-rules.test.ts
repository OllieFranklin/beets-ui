// @vitest-environment node
import { resolve } from "node:path";

import { ESLint } from "eslint";
import tseslint from "typescript-eslint";
import { beforeAll, describe, expect, it } from "vitest";

// The lint rules that keep pages to the kit and the kit to the tokens
// (engineering/kit-rules.md), run on sample source text through ESLint's API.
// The samples never exist on disk, so `just lint` doesn't see them. Type-aware
// rules are turned off, because the TypeScript project only knows files on
// disk; none of the rules tested here need types.
//
// Under CI=true, typescript-eslint infers a "single run" and builds a program
// anyway. Rules that use types when a program exists (vue/no-ref-as-operand)
// then crash inside TypeScript on a sample that imports a real module. So the
// inference is turned off here, as it is outside CI.

const root = resolve(import.meta.dirname, "../..");
const eslint = new ESLint({
  cwd: root,
  flags: ["unstable_native_nodejs_ts_config"],
  overrideConfig: [
    tseslint.configs.disableTypeChecked,
    { languageOptions: { parserOptions: { disallowAutomaticSingleRunInference: true } } },
  ],
});

const kitFile = "frontend/src/components/ui/Sample.vue";
const pageFile = "frontend/src/pages/sample.vue";

async function ruleIds(file: string, source: string): Promise<(string | null)[]> {
  const [result] = await eslint.lintText(source, { filePath: resolve(root, file) });
  if (result === undefined) {
    throw new Error("ESLint returned no result");
  }
  return result.messages.map((message) => message.ruleId ?? message.message);
}

function component(template: string, script = ""): string {
  return `<script setup lang="ts">\n${script}\n</script>\n\n<template>\n  ${template}\n</template>\n`;
}

// The first lint loads ESLint's config, its plugins and the Tailwind design
// system, which takes seconds, longer on a busy machine. Doing it once here,
// with its own limit, keeps each test's 5 s limit for its own lint.
beforeAll(async () => {
  await ruleIds(kitFile, component("<div />"));
}, 60_000);

describe("in the kit", () => {
  it.each([
    ["a default Tailwind class", `<div class="p-4" />`, "better-tailwindcss/no-unknown-classes"],
    ["a default colour", `<div class="bg-red-500" />`, "better-tailwindcss/no-unknown-classes"],
    ["an unknown breakpoint", `<div class="lg:p-md" />`, "better-tailwindcss/no-unknown-classes"],
    ["an arbitrary value", `<div class="p-[13px]" />`, "better-tailwindcss/no-restricted-classes"],
    [
      "a CSS-variable value",
      `<div class="p-(--spacing-md)" />`,
      "better-tailwindcss/no-restricted-classes",
    ],
    [
      "a bad class in a :class binding",
      `<div :class="['p-md', 'm-7']" />`,
      "better-tailwindcss/no-unknown-classes",
    ],
    ["a style attribute", `<div style="padding: 3px" />`, "vue/no-restricted-static-attribute"],
    ["a style binding", `<div :style="{ padding: '3px' }" />`, "vue/no-restricted-v-bind"],
    ["an important modifier", `<div class="p-md!" />`, "better-tailwindcss/no-restricted-classes"],
    [
      "conflicting classes",
      `<div class="p-md p-lg" />`,
      "better-tailwindcss/no-conflicting-classes",
    ],
    ["a duplicate class", `<div class="p-md p-md" />`, "better-tailwindcss/no-duplicate-classes"],
    ["a deprecated class", `<div class="flex-grow" />`, "better-tailwindcss/no-deprecated-classes"],
    ["an object v-bind", `<div v-bind="{ class: 'p-4' }" />`, "vue/no-restricted-v-bind"],
    ["a dynamic attribute name", `<div :[attr]="'color: red'" />`, "vue/no-restricted-syntax"],
    ["a deprecated element", `<center />`, "vue/no-deprecated-html-elements"],
    ["an undeclared slot", `<div><slot /></div>`, "vue/require-explicit-slots"],
  ])("reports %s", async (_case, template, rule) => {
    const source = component(template, `const attr = "style";`);

    expect(await ruleIds(kitFile, source)).toContain(rule);
  });

  it("reports a bad class in a …Classes variant map", async () => {
    const script = `
defineProps<{ tone: "calm" | "loud" }>();
const toneClasses = { calm: "bg-accent", loud: "bg-red-500" } satisfies Record<string, string>;`;
    const source = component(`<div :class="toneClasses[tone]" />`, script);

    expect(await ruleIds(kitFile, source)).toEqual(["better-tailwindcss/no-unknown-classes"]);
  });

  it("reports a <style> block", async () => {
    const source = `${component("<div />")}\n<style>\ndiv { color: red; }\n</style>\n`;

    expect(await ruleIds(kitFile, source)).toContain("vue/no-restricted-block");
  });

  it.each([
    ["a runtime prop declaration", `defineProps({ gap: String });`, "vue/define-props-declaration"],
    [
      "a render function",
      `import { h } from "vue";\nconst Big = () => h("h1", { class: "p-4" });`,
      "no-restricted-imports",
    ],
  ])("reports %s", async (_case, script, rule) => {
    expect(await ruleIds(kitFile, component("<div />", script))).toContain(rule);
  });

  it("accepts token classes, a breakpoint and a variant map", async () => {
    const script = `
defineProps<{ gap: "sm" | "md" }>();
defineSlots<{ default: () => unknown }>();
const gapClasses = { sm: "gap-sm", md: "gap-md" } satisfies Record<string, string>;`;
    const template = `<div class="flex bg-surface-raised p-md wide:p-xl" :class="gapClasses[gap]"><h2 class="text-lg font-bold"><slot /></h2></div>`;

    expect(await ruleIds(kitFile, component(template, script))).toEqual([]);
  });
});

// Lint checks class strings only in templates and in `…Classes` variables, so
// a bound class may come only from those.
describe("where a bound class comes from", () => {
  const props = `const { size = "md", on = false } = defineProps<{ size?: "sm" | "md"; on?: boolean }>();`;

  it.each([
    ["a template literal", "", "`w-${size}`", "better-tailwindcss/no-concatenated-classes"],
    ["concatenation", "", "'w-' + size", "better-tailwindcss/no-concatenated-classes"],
    [
      "a template literal in a …Classes map",
      "const sizeClasses = { sm: `w-${size}`, md: 'w-md' };",
      "sizeClasses[size]",
      "better-tailwindcss/no-concatenated-classes",
    ],
    [
      "a bad class returned by a …Classes function",
      "const sizeClasses = (s: string) => (s === 'sm' ? 'w-big' : 'w-md');",
      "sizeClasses(size)",
      "better-tailwindcss/no-unknown-classes",
    ],
    [
      "a function declaration named …Classes",
      "function sizeClasses(s: string): string { return s === 'sm' ? 'w-big' : 'w-md'; }",
      "sizeClasses(size)",
      "no-restricted-syntax",
    ],
    [
      "a function call",
      "function pick(s: string): string { return s; }",
      "pick(size)",
      "vue/no-restricted-syntax",
    ],
    ["a plain variable", "const picked = 'w-md';", "picked", "vue/no-restricted-syntax"],
    [
      "a plain variable in an array",
      "const picked = 'w-md';",
      "['flex', picked]",
      "vue/no-restricted-syntax",
    ],
    [
      "a plain variable in a conditional",
      "const picked = 'w-md';",
      "on ? picked : 'w-sm'",
      "vue/no-restricted-syntax",
    ],
    [
      "a lookup in a map not named …Classes",
      "const sizes = { sm: 'w-sm', md: 'w-md' };",
      "sizes[size]",
      "vue/no-restricted-syntax",
    ],
    [
      "such a lookup in a conditional",
      "const sizes = { sm: 'w-big', md: 'w-md' };",
      "on ? sizes[size] : 'p-md'",
      "vue/no-restricted-syntax",
    ],
    [
      "such a lookup after &&",
      "const sizes = { sm: 'w-big', md: 'w-md' };",
      "on && sizes[size]",
      "vue/no-restricted-syntax",
    ],
    [
      "a plain variable as a computed object key",
      "const picked = 'w-big';",
      "{ [picked]: on }",
      "vue/no-restricted-syntax",
    ],
    [
      "a plain variable before ||",
      "const picked = 'w-big';",
      "picked || 'w-sm'",
      "vue/no-restricted-syntax",
    ],
    ["a nested property", "const o = { a: { b: 'w-big' } };", "o.a.b", "vue/no-restricted-syntax"],
    [
      "a …Classes computed value",
      "import { computed } from 'vue';\nconst pickedClasses = computed(() => (on ? 'p-4' : 'p-sm'));",
      "pickedClasses",
      "no-restricted-syntax",
    ],
    [
      "a …Classes computed value behind satisfies",
      "import { computed } from 'vue';\nconst pickedClasses = computed(() => 'p-4') satisfies object;",
      "pickedClasses",
      "no-restricted-syntax",
    ],
    [
      "a …Classes alias of an unchecked map",
      "const sizes = { sm: 'w-big', md: 'w-md' };\nconst sizeClasses = sizes;",
      "sizeClasses[size]",
      "no-restricted-syntax",
    ],
  ])("reports %s", async (_case, script, binding, rule) => {
    const source = component(`<div :class="${binding}" />`, `${props}\n${script}`);

    expect(await ruleIds(kitFile, source)).toContain(rule);
  });

  it("accepts literals, conditions and lookups in …Classes variables", async () => {
    const script = `${props}
const sizeClasses = { sm: "w-sm", md: "w-md" } satisfies Record<string, string>;
const kindClasses = { sm: "bg-accent", md: "bg-danger" } as const;
const pickedClasses = (picked: boolean) => (picked ? "p-md" : "p-sm");
const flexClasses = "flex";`;
    const bindings = [
      "sizeClasses[size]",
      "[sizeClasses[size], pickedClasses(on), flexClasses]",
      "on ? 'bg-accent' : 'bg-surface'",
      "on ? sizeClasses[size] : kindClasses[size]",
      "{ 'font-bold': on, flex: on }",
      "[kindClasses[size], on && 'text-sm']",
    ];
    const template = bindings.map((binding) => `<div :class="${binding}" />`).join("\n  ");
    const source = component(`<div>\n  ${template}\n</div>`, script);

    expect(await ruleIds(kitFile, source)).toEqual([]);
  });
});

describe("outside the kit", () => {
  it.each([
    ["a class attribute", `<Text class="p-md">Hi</Text>`, "vue/no-restricted-static-attribute"],
    ["a class binding", `<Text :class="'p-md'">Hi</Text>`, "vue/no-restricted-v-bind"],
    [
      "a style attribute",
      `<Text style="color: red">Hi</Text>`,
      "vue/no-restricted-static-attribute",
    ],
    ["a style binding", `<Text :style="{ color: 'red' }">Hi</Text>`, "vue/no-restricted-v-bind"],
    ["a raw h1", `<h1>Hi</h1>`, "vue/no-restricted-html-elements"],
    ["a raw h4", `<h4>Hi</h4>`, "vue/no-restricted-html-elements"],
    ["a raw p", `<p>Hi</p>`, "vue/no-restricted-html-elements"],
    ["a raw main", `<main>Hi</main>`, "vue/no-restricted-html-elements"],
    ["a raw header", `<header>Hi</header>`, "vue/no-restricted-html-elements"],
    ["a raw button", `<button type="button">Hi</button>`, "vue/no-restricted-html-elements"],
    ["a raw input", `<input type="text" />`, "vue/no-restricted-html-elements"],
    ["a raw label", `<label>Hi</label>`, "vue/no-restricted-html-elements"],
    ["a raw link", `<a href="/inbox">Hi</a>`, "vue/no-restricted-html-elements"],
    [
      "a raw details",
      `<details><summary>Hi</summary>There</details>`,
      "vue/no-restricted-html-elements",
    ],
    ["a raw table", `<table><tr><td>Hi</td></tr></table>`, "vue/no-restricted-html-elements"],
    ["a raw td", `<td>Hi</td>`, "vue/no-restricted-html-elements"],
    [
      "a dynamic component",
      `<component :is="'h1'">Hi</component>`,
      "vue/no-restricted-html-elements",
    ],
    ["an object v-bind", `<Text v-bind="{ class: 'p-md' }">Hi</Text>`, "vue/no-restricted-v-bind"],
    ["a dynamic attribute name", `<Text :[attr]="'p-4'">Hi</Text>`, "vue/no-restricted-syntax"],
  ])("reports %s", async (_case, template, rule) => {
    const source = component(
      template,
      `import Text from "../components/ui/Text.vue";\nconst attr = "class";`,
    );

    expect(await ruleIds(pageFile, source)).toContain(rule);
  });

  it("reports a <style> block", async () => {
    const source = `${component("<span />")}\n<style>\nspan { color: red; }\n</style>\n`;

    expect(await ruleIds(pageFile, source)).toContain("vue/no-restricted-block");
  });

  it("accepts a page built only from the kit", async () => {
    const script = `
import Alert from "../components/ui/Alert.vue";
import Button from "../components/ui/Button.vue";
import Cluster from "../components/ui/Cluster.vue";
import Heading from "../components/ui/Heading.vue";
import Page from "../components/ui/Page.vue";
import Stack from "../components/ui/Stack.vue";
import Text from "../components/ui/Text.vue";`;
    const template = `<Page title="Sample">
    <Stack gap="lg">
      <Heading :level="2">Section</Heading>
      <Cluster gap="sm">
        <Text size="sm" tone="muted">One</Text>
        <Text weight="bold">Two <span data-testid="two">2</span></Text>
      </Cluster>
      <Alert tone="warning">Careful</Alert>
      <Button :disabled="false" @click="undefined">Go</Button>
    </Stack>
  </Page>`;

    expect(await ruleIds(pageFile, component(template, script))).toEqual([]);
  });
});

describe("accessibility", () => {
  it.each([
    ["an image without alt text", `<img src="cover.jpg" />`, "vuejs-accessibility/alt-text"],
    [
      "a click handler on a div without a key handler",
      `<div @click="go">Go</div>`,
      "vuejs-accessibility/click-events-have-key-events",
    ],
    ["an unknown ARIA attribute", `<div aria-labeledby="x" />`, "vuejs-accessibility/aria-props"],
    ["a positive tabindex", `<div tabindex="2" />`, "vuejs-accessibility/tabindex-no-positive"],
  ])("reports %s, in the kit and outside it", async (_case, template, rule) => {
    const source = component(template, "function go() {}");

    expect(await ruleIds(kitFile, source)).toContain(rule);
    expect(await ruleIds(pageFile, source)).toContain(rule);
  });

  it("accepts the kit's button", async () => {
    const source = component(`<button type="button" @click="go">Go</button>`, "function go() {}");

    expect(await ruleIds(kitFile, source)).toEqual([]);
  });
});

// The kit's Table places its rows at offsets the virtualizer computes, so it
// alone may bind a style. Everywhere else, the bans above still apply.
describe("the kit's Table", () => {
  const tableFile = "frontend/src/components/ui/Table.vue";

  it("may bind a style", async () => {
    const source = component(`<div :style="{ height: '10px' }" />`);

    expect(await ruleIds(tableFile, source)).toEqual([]);
  });

  it("reports a style attribute", async () => {
    const source = component(`<div style="height: 10px" />`);

    expect(await ruleIds(tableFile, source)).toContain("vue/no-restricted-static-attribute");
  });

  it("reports an object v-bind", async () => {
    const source = component(`<div v-bind="{ style: 'height: 10px' }" />`);

    expect(await ruleIds(tableFile, source)).toContain("vue/no-restricted-v-bind");
  });
});

// Reka UI's parts and the router's link are wrapped by the kit, which gives
// them the kit's styling; nothing else imports them.
describe("parts only the kit uses", () => {
  it.each([
    ["Reka UI", `import { TreeRoot } from "reka-ui";\nexport const t = TreeRoot;`],
    ["the router's link", `import { RouterLink } from "vue-router";\nexport const l = RouterLink;`],
  ])("reports %s outside the kit", async (_case, source) => {
    expect(await ruleIds("frontend/src/components/sample.ts", source)).toContain(
      "no-restricted-imports",
    );
    expect(await ruleIds(pageFile, component("<div />", source))).toContain(
      "no-restricted-imports",
    );
  });

  it("accepts them in the kit", async () => {
    const source = `import { TreeRoot } from "reka-ui";\nimport { RouterLink } from "vue-router";\nexport const parts = [TreeRoot, RouterLink];`;

    expect(await ruleIds("frontend/src/components/ui/sample.ts", source)).toEqual([]);
  });

  it("accepts the rest of the router outside the kit", async () => {
    const source = `import { useRoute } from "vue-router";\nexport const route = useRoute;`;

    expect(await ruleIds("frontend/src/components/sample.ts", source)).toEqual([]);
  });
});

// Components never call the API. Only the composables in src/queries/ do, and
// the client in src/api/ that they use.
describe("calling the API", () => {
  const queryFile = "frontend/src/queries/sample.ts";
  const clientImport = `import { api } from "../api/client";\nexport const get = () => api.GET("/api/health");`;

  it.each([
    ["the API client", clientImport, "no-restricted-imports"],
    [
      "openapi-fetch",
      `import createClient from "openapi-fetch";\nexport const c = createClient;`,
      "no-restricted-imports",
    ],
    ["fetch", `export const get = () => fetch("/api/health");`, "no-restricted-globals"],
    [
      "globalThis.fetch",
      `export const get = () => globalThis.fetch("/api/health");`,
      "no-restricted-properties",
    ],
    [
      "window.fetch",
      `export const get = () => window.fetch("/api/health");`,
      "no-restricted-properties",
    ],
  ])("reports %s outside src/queries/", async (_case, source, rule) => {
    expect(await ruleIds("frontend/src/components/sample.ts", source)).toContain(rule);
    expect(await ruleIds(pageFile, component("<div />", source))).toContain(rule);
  });

  it("accepts the API client and fetch in src/queries/", async () => {
    const source = `${clientImport}\nexport const raw = () => fetch("/api/health");`;

    expect(await ruleIds(queryFile, source)).toEqual([]);
  });

  it("still bans the API client outside the kit, where Reka UI is banned too", async () => {
    expect(await ruleIds(pageFile, component("<div />", clientImport))).toContain(
      "no-restricted-imports",
    );
  });

  it("still bans render functions outside src/queries/", async () => {
    const source = `import { h } from "vue";\nexport const big = () => h("h1");`;

    expect(await ruleIds("frontend/src/components/sample.ts", source)).toContain(
      "no-restricted-imports",
    );
  });
});
