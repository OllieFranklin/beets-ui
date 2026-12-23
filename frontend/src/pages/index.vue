<script setup lang="ts">
import { computed } from "vue";

import Alert from "../components/ui/Alert.vue";
import Page from "../components/ui/Page.vue";
import Table from "../components/ui/Table.vue";
import type { Column } from "../components/ui/table";
import Text from "../components/ui/Text.vue";
import { formatLength } from "../format";
import { errorMessage } from "../queries/errors";
import { type Track, useTracks } from "../queries/tracks";

// Every track in the library, in the API's order.
const tracks = useTracks();

// Tracks already loaded stay on screen when a later refetch fails, with the
// failure above them, so the list and its scroll position aren't lost.
type View =
  | { kind: "loading" }
  | { kind: "failed"; message: string }
  | { kind: "loaded"; tracks: Track[]; refreshFailed: string | null };

const view = computed((): View => {
  const data = tracks.data.value;
  const error = tracks.error.value;
  const message = error === null ? null : errorMessage(error);
  if (data !== undefined) {
    return { kind: "loaded", tracks: data, refreshFailed: message };
  }
  return message === null ? { kind: "loading" } : { kind: "failed", message };
});

const columns: Column<Track>[] = [
  { label: "Title", value: (track) => track.title },
  { label: "Artist", value: (track) => track.artist },
  { label: "Album", value: (track) => track.album },
  { label: "Length", value: (track) => formatLength(track.length), numeric: true },
];
</script>

<template>
  <Page title="Library">
    <Text v-if="view.kind === 'loading'" status>Loading the library…</Text>
    <Alert v-else-if="view.kind === 'failed'" tone="danger">{{ view.message }}</Alert>
    <template v-else>
      <Alert v-if="view.refreshFailed !== null" tone="warning">
        Couldn't refresh the library, so the list below may be out of date.
        {{ view.refreshFailed }}
      </Alert>
      <Text v-if="view.tracks.length === 0">The library is empty.</Text>
      <Table
        v-else
        label="Tracks"
        :columns="columns"
        :rows="view.tracks"
        :row-key="(track) => track.id"
      />
    </template>
  </Page>
</template>
