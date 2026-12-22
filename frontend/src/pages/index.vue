<script setup lang="ts">
import { onMounted, ref } from "vue";

import { api } from "../api/client";
import type { components } from "../api/schema";
import Alert from "../components/ui/Alert.vue";
import Page from "../components/ui/Page.vue";
import Text from "../components/ui/Text.vue";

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
  <Page title="beets-ui">
    <Text v-if="state.kind === 'loading'" status>Connecting to server…</Text>
    <Text v-else-if="state.kind === 'loaded'">
      Server status: {{ state.health.status }}, version
      <span data-testid="version">{{ state.health.version }}</span>
    </Text>
    <Alert v-else-if="state.kind === 'failed'" tone="danger">
      Could not reach the server: {{ state.message }}
    </Alert>
  </Page>
</template>
