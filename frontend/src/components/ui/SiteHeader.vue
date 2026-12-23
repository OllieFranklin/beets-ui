<script setup lang="ts">
// The bar at the top of every page: the app's name, the links between pages,
// and a slot for what every page shows beside them, such as the server's
// version.
defineProps<{ name: string }>();
defineSlots<{ default: () => unknown; links: () => unknown }>();
</script>

<template>
  <header class="border-b border-border bg-surface-raised">
    <div
      class="mx-auto flex w-full max-w-page flex-wrap items-baseline justify-between gap-x-md gap-y-xs px-md py-sm wide:px-xl"
    >
      <div class="flex flex-wrap items-baseline gap-x-lg gap-y-xs">
        <span class="text-md font-bold">{{ name }}</span>
        <nav aria-label="Pages" class="flex flex-wrap gap-md">
          <slot name="links" />
        </nav>
      </div>
      <slot />
    </div>
  </header>
</template>
