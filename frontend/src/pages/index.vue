<script setup lang="ts">
import { computed } from "vue";

import Alert from "../components/ui/Alert.vue";
import Button from "../components/ui/Button.vue";
import Page from "../components/ui/Page.vue";
import Stack from "../components/ui/Stack.vue";
import Table from "../components/ui/Table.vue";
import type { Column } from "../components/ui/table";
import Text from "../components/ui/Text.vue";
import { formatLength } from "../format";
import { errorCode, errorMessage } from "../queries/errors";
import { useCreateLibrary } from "../queries/library";
import { type Track, useTracks } from "../queries/tracks";

// Every track in the library, in the API's order.
const tracks = useTracks();
// On a new install there is no library yet, and the page offers to create one.
const createLibrary = useCreateLibrary();

// Tracks already loaded stay on screen when a later refetch fails, with the
// failure above them, so the list and its scroll position aren't lost.
type View =
  | { kind: "loading" }
  | { kind: "noLibrary"; creating: boolean; createFailed: string | null }
  | { kind: "failed"; message: string }
  | { kind: "loaded"; tracks: Track[]; refreshFailed: string | null };

const view = computed((): View => {
  const data = tracks.data.value;
  const error = tracks.error.value;
  const message = error === null ? null : errorMessage(error);
  if (data !== undefined) {
    return { kind: "loaded", tracks: data, refreshFailed: message };
  }
  if (error !== null && errorCode(error) === "library_not_found") {
    const createError = createLibrary.error.value;
    return {
      kind: "noLibrary",
      creating: createLibrary.isPending.value,
      createFailed: createError === null ? null : errorMessage(createError),
    };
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
    <Stack v-else-if="view.kind === 'noLibrary'">
      <Alert tone="info">
        No library was found in the config folder. If this is a new install, create one. If you
        expected to see your library, check that the folder holding your library.db is mounted as
        /config.
      </Alert>
      <Alert v-if="view.createFailed !== null" tone="danger">{{ view.createFailed }}</Alert>
      <Button :disabled="view.creating" @click="createLibrary.mutate()">
        {{ view.creating ? "Creating the library…" : "Create a library" }}
      </Button>
    </Stack>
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
