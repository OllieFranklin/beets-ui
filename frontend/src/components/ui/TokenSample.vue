<script setup lang="ts">
import { computed } from "vue";

import type { Color, Radius, Space } from "./tokens";

// Shows one design token, for the kit page.
type Token =
  | { kind: "color"; name: Color }
  | { kind: "space"; name: Space }
  | { kind: "radius"; name: Radius }
  | { kind: "shadow"; name: "raised" };

const { token } = defineProps<{ token: Token }>();

const colorClasses = {
  surface: "bg-surface",
  "surface-raised": "bg-surface-raised",
  text: "bg-text",
  "text-muted": "bg-text-muted",
  border: "bg-border",
  accent: "bg-accent",
  danger: "bg-danger",
  warning: "bg-warning",
  success: "bg-success",
} satisfies Record<Color, string>;

const spaceClasses = {
  xs: "w-xs",
  sm: "w-sm",
  md: "w-md",
  lg: "w-lg",
  xl: "w-xl",
} satisfies Record<Space, string>;

const radiusClasses = {
  sm: "rounded-sm",
  md: "rounded-md",
} satisfies Record<Radius, string>;

// The sample's shape, then the class that shows the token itself.
const kindClasses = {
  color: "size-xl rounded-sm border border-border",
  space: "h-md bg-accent",
  radius: "size-xl border border-border bg-surface-raised",
  shadow: "size-xl rounded-sm bg-surface-raised",
} satisfies Record<Token["kind"], string>;

const tokenClasses = computed(() => {
  switch (token.kind) {
    case "color":
      return colorClasses[token.name];
    case "space":
      return spaceClasses[token.name];
    case "radius":
      return radiusClasses[token.name];
    case "shadow":
      return "shadow-raised";
  }
});
</script>

<template>
  <div class="flex min-w-xl flex-col items-start gap-xs">
    <div :class="[kindClasses[token.kind], tokenClasses]" />
    <span class="text-sm text-text-muted">{{ token.name }}</span>
  </div>
</template>
