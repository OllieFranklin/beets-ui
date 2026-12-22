<script setup lang="ts">
import Heading from "./Heading.vue";

// One per route: the page's title, and the width its content may take.
defineProps<{ title: string }>();
defineSlots<{ default: () => unknown }>();
</script>

<template>
  <main class="mx-auto flex w-full max-w-page flex-col gap-lg px-md py-lg wide:px-xl wide:py-xl">
    <Heading :level="1">{{ title }}</Heading>
    <slot />
  </main>
</template>
