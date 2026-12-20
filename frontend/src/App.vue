<script setup lang="ts">
import { onMounted, ref } from "vue";

import { api } from "./api/client";
import type { components } from "./api/schema";

type Health = components["schemas"]["Health"];

type State =
  { kind: "loading" } | { kind: "loaded"; health: Health } | { kind: "failed"; message: string };

const state = ref<State>({ kind: "loading" });

async function loadHealth(): Promise<void> {
  try {
    const { data, response } = await api.GET("/api/health");
    state.value =
      data === undefined
        ? { kind: "failed", message: `Server responded with HTTP ${String(response.status)}` }
        : { kind: "loaded", health: data };
  } catch (error: unknown) {
    state.value = {
      kind: "failed",
      message: error instanceof Error ? error.message : "Request failed",
    };
  }
}

onMounted(() => {
  void loadHealth();
});
</script>

<template>
  <main>
    <h1>beets-ui</h1>
    <p v-if="state.kind === 'loading'" role="status">Connecting to server…</p>
    <p v-else-if="state.kind === 'loaded'">
      Server status: {{ state.health.status }}, version
      <span data-testid="version">{{ state.health.version }}</span>
    </p>
    <p v-else-if="state.kind === 'failed'" role="alert">
      Could not reach the server: {{ state.message }}
    </p>
  </main>
</template>
