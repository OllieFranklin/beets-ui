<script setup lang="ts">
// A heading. The level is the document outline; the size follows from it.
type Level = 1 | 2 | 3;

const { level } = defineProps<{ level: Level }>();
defineSlots<{ default: () => unknown }>();

const levelClasses = {
  1: "text-lg font-bold",
  2: "text-md font-bold",
  3: "text-sm font-bold text-text-muted",
} satisfies Record<Level, string>;
</script>

<template>
  <component :is="`h${String(level)}`" :class="levelClasses[level]">
    <slot />
  </component>
</template>
