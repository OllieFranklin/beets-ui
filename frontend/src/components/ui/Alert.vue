<script setup lang="ts">
// A message about the state of the page. `danger` interrupts a screen reader
// (role "alert"); the others are announced politely (role "status").
type Tone = "info" | "success" | "warning" | "danger";

const { tone } = defineProps<{ tone: Tone }>();
defineSlots<{ default: () => unknown }>();

const toneClasses = {
  info: "border-accent",
  success: "border-success",
  warning: "border-warning",
  danger: "border-danger",
} satisfies Record<Tone, string>;
</script>

<template>
  <div
    class="rounded-md border border-l-4 bg-surface-raised px-md py-sm text-md shadow-raised"
    :class="toneClasses[tone]"
    :role="tone === 'danger' ? 'alert' : 'status'"
  >
    <slot />
  </div>
</template>
