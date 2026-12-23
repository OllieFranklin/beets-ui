<script setup lang="ts">
import { formatCount } from "../format";
import type { AlbumResult } from "../queries/imports";
import LeftOutFiles from "./LeftOutFiles.vue";
import Stack from "./ui/Stack.vue";
import Text from "./ui/Text.vue";

// The albums an import has finished, in the order Beets found them: what
// happened to each, and the files it left out.
const { albums } = defineProps<{ albums: AlbumResult[] }>();

function describe(album: AlbumResult): string {
  switch (album.result) {
    case "imported":
      return [
        album.tags === "candidate"
          ? "Imported with the release's tags"
          : "Imported with its files' own tags",
        formatCount(album.track_count, "track"),
      ].join(" · ");
    case "skipped_duplicate":
      return "Skipped: the library already has an album by this artist with this title";
    case "skipped":
      return "Skipped";
    case "not_imported":
      return "Not imported: the import was stopped";
  }
}
</script>

<template>
  <Stack v-for="album in albums" :key="album.folders.join('/')" gap="xs">
    <Text weight="bold">{{ album.folders.join(", ") }}</Text>
    <Text size="sm" tone="muted">{{ describe(album) }}</Text>
    <LeftOutFiles :files="album.left_out" />
  </Stack>
</template>
