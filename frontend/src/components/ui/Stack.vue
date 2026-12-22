<script setup lang="ts">
import type { Space } from "./tokens";

// Children in a column.
const { gap = "md" } = defineProps<{ gap?: Space }>();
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
  <div class="flex flex-col" :class="gapClasses[gap]">
    <slot />
  </div>
</template>
