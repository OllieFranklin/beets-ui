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

type View =
  { kind: "loading" } | { kind: "failed"; message: string } | { kind: "loaded"; tracks: Track[] };

const view = computed((): View => {
  const error = tracks.error.value;
  if (error !== null) {
    return { kind: "failed", message: errorMessage(error) };
  }
  const data = tracks.data.value;
  return data === undefined ? { kind: "loading" } : { kind: "loaded", tracks: data };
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
    <Text v-else-if="view.tracks.length === 0">The library is empty.</Text>
    <Table
      v-else
      label="Tracks"
      :columns="columns"
      :rows="view.tracks"
      :row-key="(track) => track.id"
    />
  </Page>
</template>
