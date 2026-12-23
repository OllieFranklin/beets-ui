<script setup lang="ts">
import type { BadgeTone } from "./badge";

// A short label for the state of something, such as an album's result in an
// import. The tone colours it; its words say the same, so colour is never the
// only sign.
const { tone = "neutral" } = defineProps<{ tone?: BadgeTone }>();
defineSlots<{ default: () => unknown }>();

const toneClasses = {
  neutral: "border-border text-text-muted",
  success: "border-success text-success",
  warning: "border-warning text-warning",
  danger: "border-danger text-danger",
} satisfies Record<BadgeTone, string>;
</script>

<template>
  <span
    class="inline-block self-start rounded-md border bg-surface-raised px-sm text-sm font-bold whitespace-nowrap"
    :class="toneClasses[tone]"
  >
    <slot />
  </span>
</template>
