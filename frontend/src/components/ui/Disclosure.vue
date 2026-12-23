<script setup lang="ts">
// Content hidden until opened, under a summary that says what it holds, such
// as the files an album leaves out. Closed to begin with. A native
// `<details>`, so the browser makes the summary a control a keyboard and a
// screen reader can use.
const { summary } = defineProps<{ summary: string }>();
defineSlots<{ default: () => unknown }>();
</script>

<template>
  <details class="text-md text-text">
    <summary
      class="cursor-pointer rounded-sm text-text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
    >
      {{ summary }}
    </summary>
    <div class="flex flex-col gap-xs pt-xs pl-md">
      <slot />
    </div>
  </details>
</template>
