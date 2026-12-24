<script setup lang="ts">
import { useId } from "vue";

import { inputClasses } from "./field";

// A line of text to type, such as a search term, with its visible label.
// `v-model` holds the text. Enter emits `enter`, so a page can act on it as
// it would on the field's button. `disabled` stops typing, such as while the
// request the field is for runs. A `numeric` field, such as a year, offers a
// keypad of digits on a touch screen; it still holds text.
const { label, disabled, numeric } = defineProps<{
  label: string;
  disabled?: boolean;
  numeric?: boolean;
}>();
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
      :class="inputClasses"
      :inputmode="numeric ? 'numeric' : undefined"
      :disabled="disabled"
      @keydown.enter="emit('enter')"
    />
  </label>
</template>
