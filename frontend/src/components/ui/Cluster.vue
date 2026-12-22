<script setup lang="ts">
import type { Space } from "./tokens";

// Children in a row that wraps onto more lines when it runs out of width.
const { gap = "sm" } = defineProps<{ gap?: Space }>();
defineSlots<{ default: () => unknown }>();

const gapClasses = {
  xs: "gap-xs",
  sm: "gap-sm",
  md: "gap-md",
  lg: "gap-lg",
  xl: "gap-xl",
} satisfies Record<Space, string>;
</script>

<template>
  <div class="flex flex-wrap items-start" :class="gapClasses[gap]">
    <slot />
  </div>
</template>
