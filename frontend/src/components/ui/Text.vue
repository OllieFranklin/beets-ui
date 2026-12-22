<script setup lang="ts">
import type { TextSize, Weight } from "./tokens";

type Tone = "default" | "muted";

// A paragraph. `status` marks text that changes while the page waits, such as
// a loading message, so that screen readers announce it.
const {
  size = "md",
  weight = "regular",
  tone = "default",
  status,
} = defineProps<{ size?: TextSize; weight?: Weight; tone?: Tone; status?: boolean }>();
defineSlots<{ default: () => unknown }>();

const sizeClasses = {
  sm: "text-sm",
  md: "text-md",
  lg: "text-lg",
} satisfies Record<TextSize, string>;

const weightClasses = {
  regular: "font-regular",
  bold: "font-bold",
} satisfies Record<Weight, string>;

const toneClasses = {
  default: "text-text",
  muted: "text-text-muted",
} satisfies Record<Tone, string>;
</script>

<template>
  <p
    :class="[sizeClasses[size], weightClasses[weight], toneClasses[tone]]"
    :role="status ? 'status' : undefined"
  >
    <slot />
  </p>
</template>
