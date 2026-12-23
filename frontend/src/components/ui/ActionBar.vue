<script setup lang="ts">
// The actions on what a screen is deciding, kept in view at the bottom of the
// window: the ways out at the start, and the one forward action at the end.
// On a narrow screen the forward action wraps onto a line of its own.
defineSlots<{ start: () => unknown; end: () => unknown }>();
</script>

<template>
  <div
    class="sticky bottom-xs flex flex-wrap items-center gap-sm rounded-md border border-border bg-surface-raised px-md py-sm shadow-raised"
  >
    <div class="flex flex-wrap gap-sm">
      <slot name="start" />
    </div>
    <div class="ml-auto flex flex-wrap items-center gap-sm">
      <slot name="end" />
    </div>
  </div>
</template>
