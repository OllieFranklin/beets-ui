<script setup lang="ts">
import { RouterLink } from "vue-router";
import type { RouteNamedMap } from "vue-router/auto-routes";

// A link to a page of the app. The link to the page being shown is marked, in
// bold, and as the current page (`aria-current="page"`) for screen readers.
// `to` is a route from src/pages/ without parameters, so a link to a page that
// doesn't exist fails the type check: the router itself takes any string.
type Page = Exclude<keyof RouteNamedMap, "/[...path]">;
const { to } = defineProps<{ to: Page }>();
defineSlots<{ default: () => unknown }>();

const currentClasses = (current: boolean) =>
  current ? "font-bold text-text" : "text-accent hover:underline";
</script>

<template>
  <RouterLink v-slot="{ href, navigate, isExactActive }" :to="to" custom>
    <a
      :href="href"
      class="rounded-sm text-md underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      :class="currentClasses(isExactActive)"
      :aria-current="isExactActive ? 'page' : undefined"
      @click="navigate"
    >
      <slot />
    </a>
  </RouterLink>
</template>
