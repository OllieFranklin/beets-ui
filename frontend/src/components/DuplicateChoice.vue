<script setup lang="ts">
import { computed } from "vue";

import { formatCount, formatDate } from "../format";
import type { DuplicateChoice, ExistingAlbum, MatchDetail } from "../queries/imports";
import Alert from "./ui/Alert.vue";
import ChoiceList from "./ui/ChoiceList.vue";
import Stack from "./ui/Stack.vue";
import Table from "./ui/Table.vue";
import type { Column } from "./ui/table";
import Text from "./ui/Text.vue";

// The albums already in the library that the chosen option would duplicate,
// next to the album being imported with it, and the choice of what to do with
// them: replace them or keep both. Nothing is chosen to begin with
// (`v-model:chosen`). The album being imported is described by what the
// option would store (`detail`) and its files' formats.
const { existing, detail, formats, disabled } = defineProps<{
  existing: ExistingAlbum[];
  detail: MatchDetail;
  formats: string[];
  disabled: boolean;
}>();
const chosen = defineModel<DuplicateChoice | undefined>("chosen");

type Row = { label: string; values: (string | null)[] };

function tag(name: "albumartist" | "album" | "year"): string | null {
  return detail.album_tags.find((each) => each.tag === name)?.after ?? null;
}

const rows = computed((): Row[] => [
  {
    label: "Album artist",
    values: [...existing.map((album) => album.album_artist), tag("albumartist")],
  },
  { label: "Album", values: [...existing.map((album) => album.album), tag("album")] },
  {
    label: "Year",
    values: [
      ...existing.map((album) => (album.year === null ? null : String(album.year))),
      tag("year"),
    ],
  },
  {
    label: "Tracks",
    values: [
      ...existing.map((album) => formatCount(album.track_count, "track")),
      formatCount(detail.files.length, "track"),
    ],
  },
  {
    label: "Formats",
    values: [
      ...existing.map((album) => album.formats.join(", ") || null),
      formats.join(", ") || null,
    ],
  },
  {
    label: "Added",
    values: [
      ...existing.map((album) => (album.added === null ? null : formatDate(album.added))),
      "Not yet",
    ],
  },
]);

const columns = computed((): Column<Row>[] => [
  { label: "Detail", value: (row) => row.label },
  ...existing.map((_, index) => ({
    label: existing.length === 1 ? "In the library" : `In the library (${String(index + 1)})`,
    value: (row: Row) => row.values[index] ?? null,
  })),
  { label: "Being imported", value: (row) => row.values[existing.length] ?? null },
]);

const them = computed(() => (existing.length === 1 ? "it" : "them"));

const choices = computed(() => [
  {
    key: "replace" satisfies DuplicateChoice,
    name: `Replace ${them.value}`,
    note: `Remove ${them.value} from the library, and delete ${existing.length === 1 ? "its" : "their"} files from the music folder.`,
  },
  {
    key: "keep_both" satisfies DuplicateChoice,
    name: existing.length === 1 ? "Keep both" : "Keep them all",
    note: `Add this album beside ${them.value}.`,
  },
]);

const choose = computed({
  get: (): string | undefined => chosen.value,
  set: (key: string | undefined) => {
    chosen.value = key === "replace" || key === "keep_both" ? key : undefined;
  },
});
</script>

<template>
  <Stack gap="sm">
    <Alert tone="warning">
      The library already has
      {{ existing.length === 1 ? "an album" : `${String(existing.length)} albums` }} by this artist
      with this title. Choose whether to replace {{ them }} or keep both. To leave this album out,
      skip it.
    </Alert>
    <Table
      short
      label="The album already in the library and the one being imported"
      :columns="columns"
      :rows="rows"
      :row-key="(row) => row.label"
    />
    <ChoiceList
      v-slot="{ item }"
      v-model:chosen="choose"
      label="What to do with the album already in the library"
      :items="choices"
      :item-key="(choice) => choice.key"
      :disabled="disabled"
    >
      <Text weight="bold">{{ item.name }}</Text>
      <Text size="sm" tone="muted">{{ item.note }}</Text>
    </ChoiceList>
  </Stack>
</template>
