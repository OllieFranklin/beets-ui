<script setup lang="ts">
// The bar at the top of every page: the app's name, and a slot for what every
// page shows beside it, such as the server's version.
defineProps<{ name: string }>();
defineSlots<{ default: () => unknown }>();
</script>

<template>
  <header class="border-b border-border bg-surface-raised">
    <div
      class="mx-auto flex w-full max-w-page flex-wrap items-baseline justify-between gap-x-md gap-y-xs px-md py-sm wide:px-xl"
    >
      <span class="text-md font-bold">{{ name }}</span>
      <slot />
    </div>
  </header>
</template>
