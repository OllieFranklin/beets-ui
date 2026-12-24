<script setup lang="ts">
import { useId } from "vue";

// A line of text to type, such as a search term, with its visible label.
// `v-model` holds the text. Enter emits `enter`, so a page can act on it as
// it would on the field's button. `disabled` stops typing, such as while the
// request the field is for runs.
const { label, disabled } = defineProps<{ label: string; disabled?: boolean }>();
const emit = defineEmits<{ enter: [] }>();
const text = defineModel<string>({ required: true });

const id = useId();
</script>

<template>
  <label :for="id" class="flex w-full flex-col gap-xs text-md text-text">
    <span class="font-bold">{{ label }}</span>
    <input
      :id="id"
      v-model="text"
      type="text"
      class="w-full rounded-md border border-border bg-surface-raised px-sm py-xs text-md text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-60"
      :disabled="disabled"
      @keydown.enter="emit('enter')"
    />
  </label>
</template>
