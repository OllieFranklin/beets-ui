<script setup lang="ts">
// A short label for the state of something, such as an album's result in an
// import. The tone colours it; its words say the same, so colour is never the
// only sign.
type Tone = "neutral" | "success" | "warning" | "danger";

const { tone = "neutral" } = defineProps<{ tone?: Tone }>();
defineSlots<{ default: () => unknown }>();

const toneClasses = {
  neutral: "border-border text-text-muted",
  success: "border-success text-success",
  warning: "border-warning text-warning",
  danger: "border-danger text-danger",
} satisfies Record<Tone, string>;
</script>

<template>
  <span
    class="inline-block self-start rounded-md border bg-surface-raised px-sm text-sm font-bold whitespace-nowrap"
    :class="toneClasses[tone]"
  >
    <slot />
  </span>
</template>
