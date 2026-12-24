<script setup lang="ts">
// A button that does something on the page; never a link, and never submits a
// form. `disabled` stops it being pressed, such as while its request runs: the
// browser then neither focuses it nor sends `click`. A screen's one forward
// action is `primary`; the others, such as the ways out, are `secondary`. An
// action that can't be undone, confirmed in a ConfirmDialog, is `danger`.
type Variant = "primary" | "secondary" | "danger";

const { disabled, variant = "primary" } = defineProps<{
  disabled?: boolean;
  variant?: Variant;
}>();
const emit = defineEmits<{ click: [] }>();
defineSlots<{ default: () => unknown }>();

const variantClasses = {
  primary: "border-accent bg-accent font-bold text-surface-raised shadow-raised hover:opacity-90",
  secondary: "border-border bg-surface-raised text-text hover:bg-surface",
  danger: "border-danger bg-danger font-bold text-surface-raised shadow-raised hover:opacity-90",
} satisfies Record<Variant, string>;
</script>

<template>
  <button
    type="button"
    class="cursor-pointer self-start rounded-md border px-md py-sm text-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-60"
    :class="variantClasses[variant]"
    :disabled="disabled"
    @click="emit('click')"
  >
    <slot />
  </button>
</template>
