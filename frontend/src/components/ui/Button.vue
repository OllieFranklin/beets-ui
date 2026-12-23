<script setup lang="ts">
// A button that does something on the page; never a link, and never submits a
// form. `disabled` stops it being pressed, such as while its request runs: the
// browser then neither focuses it nor sends `click`.
const { disabled } = defineProps<{ disabled?: boolean }>();
const emit = defineEmits<{ click: [] }>();
defineSlots<{ default: () => unknown }>();
</script>

<template>
  <button
    type="button"
    class="cursor-pointer self-start rounded-md bg-accent px-md py-sm text-md font-bold text-surface-raised shadow-raised hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-60"
    :disabled="disabled"
    @click="emit('click')"
  >
    <slot />
  </button>
</template>
