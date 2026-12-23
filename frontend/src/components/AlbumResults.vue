<script setup lang="ts">
import { formatCount } from "../format";
import type { AlbumResult } from "../queries/imports";
import LeftOutFiles from "./LeftOutFiles.vue";
import Badge from "./ui/Badge.vue";
import Stack from "./ui/Stack.vue";
import Text from "./ui/Text.vue";

// The albums an import has finished, in the order Beets found them: what
// happened to each, as a badge and in a line, and the files it left out.
const { albums } = defineProps<{ albums: AlbumResult[] }>();

type Tone = "neutral" | "success" | "warning" | "danger";
type Outcome = { badge: string; tone: Tone; detail: string };

function outcome(album: AlbumResult): Outcome {
  switch (album.result) {
    case "imported":
      return {
        badge: "Imported",
        tone: "success",
        detail: [
          album.tags === "candidate" ? "With the release's tags" : "With its files' own tags",
          formatCount(album.track_count, "track"),
        ].join(" · "),
      };
    case "skipped_duplicate":
      return {
        badge: "Already in the library",
        tone: "warning",
        detail: "Skipped: the library has an album by this artist with this title",
      };
    case "skipped":
      return { badge: "Skipped", tone: "neutral", detail: "Skipped by your answer" };
    case "not_imported":
      return { badge: "Not imported", tone: "danger", detail: "The import was stopped" };
  }
}
</script>

<template>
  <Stack v-for="album in albums" :key="album.folders.join('/')" gap="xs">
    <Badge :tone="outcome(album).tone">{{ outcome(album).badge }}</Badge>
    <Text weight="bold">{{ album.folders.join(", ") }}</Text>
    <Text size="sm" tone="muted">{{ outcome(album).detail }}</Text>
    <LeftOutFiles :files="album.left_out" />
  </Stack>
</template>
