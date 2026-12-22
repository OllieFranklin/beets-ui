// @vitest-environment node
import { resolve } from "node:path";

import { ESLint } from "eslint";
import tseslint from "typescript-eslint";
import { describe, expect, it } from "vitest";

// The lint rules that keep pages to the kit and the kit to the tokens
// (engineering/frontend.md), run on sample source text through ESLint's API.
// The samples never exist on disk, so `just lint` doesn't see them. Type-aware
// rules are turned off, because the TypeScript project only knows files on
// disk; none of the rules tested here need types.

const root = resolve(import.meta.dirname, "../..");
const eslint = new ESLint({
  cwd: root,
  flags: ["unstable_native_nodejs_ts_config"],
  overrideConfig: tseslint.configs.disableTypeChecked,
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
  ])("reports %s", async (_case, template, rule) => {
    expect(await ruleIds(kitFile, component(template))).toContain(rule);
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

  it("accepts token classes, a breakpoint and a variant map", async () => {
    const script = `
defineProps<{ gap: "sm" | "md" }>();
const gapClasses = { sm: "gap-sm", md: "gap-md" } satisfies Record<string, string>;`;
    const template = `<div class="flex bg-surface-raised p-md wide:p-xl" :class="gapClasses[gap]"><h2 class="text-lg font-bold"><slot /></h2></div>`;

    expect(await ruleIds(kitFile, component(template, script))).toEqual([]);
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
  ])("reports %s", async (_case, template, rule) => {
    const source = component(template, `import Text from "../components/ui/Text.vue";`);

    expect(await ruleIds(pageFile, source)).toContain(rule);
  });

  it("reports a <style> block", async () => {
    const source = `${component("<span />")}\n<style>\nspan { color: red; }\n</style>\n`;

    expect(await ruleIds(pageFile, source)).toContain("vue/no-restricted-block");
  });

  it("accepts a page built only from the kit", async () => {
    const script = `
import Alert from "../components/ui/Alert.vue";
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
    </Stack>
  </Page>`;

    expect(await ruleIds(pageFile, component(template, script))).toEqual([]);
  });
});
