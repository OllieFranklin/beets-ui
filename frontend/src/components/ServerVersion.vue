<script setup lang="ts">
import { computed } from "vue";

import { errorMessage } from "../queries/errors";
import { useHealth } from "../queries/health";
import Text from "./ui/Text.vue";

// The server's version, shown in the header of every page. A failure says so
// here, without hiding the page below.
const health = useHealth();

type View =
  { kind: "loading" } | { kind: "failed"; message: string } | { kind: "loaded"; version: string };

const view = computed((): View => {
  const error = health.error.value;
  if (error !== null) {
    return { kind: "failed", message: errorMessage(error) };
  }
  const data = health.data.value;
  return data === undefined ? { kind: "loading" } : { kind: "loaded", version: data.version };
});
</script>

<template>
  <Text v-if="view.kind === 'loading'" size="sm" tone="muted" status>Connecting…</Text>
  <Text v-else-if="view.kind === 'failed'" size="sm" tone="muted" status>
    Server version unknown. {{ view.message }}
  </Text>
  <Text v-else size="sm" tone="muted">
    Version <span data-testid="version">{{ view.version }}</span>
  </Text>
</template>
