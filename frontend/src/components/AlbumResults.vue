<script setup lang="ts">
import { formatCount, formatFolders } from "../format";
import type { AlbumName, AlbumResult, LeftFile } from "../queries/imports";
import LeftOutFiles from "./LeftOutFiles.vue";
import Badge from "./ui/Badge.vue";
import type { BadgeTone } from "./ui/badge";
import Stack from "./ui/Stack.vue";
import Text from "./ui/Text.vue";

// The albums an import has finished, in the order Beets found them: what
// happened to each, as a badge and in a line, and the files it left out.
const { albums } = defineProps<{ albums: AlbumResult[] }>();

type Outcome = { badge: string; tone: BadgeTone; detail: string };

const tagsUsed = {
  candidate: "With the release's tags",
  own: "With its files' own tags",
  own_edited: "With its files' own tags, as you edited them",
} satisfies Record<Extract<AlbumResult, { result: "imported" }>["tags"], string>;

const named = (albums: AlbumName[]): string =>
  albums.map((album) => `${album.album_artist} – ${album.album}`).join(", ");

const WHY_LEFT: Record<LeftFile["reason"], string> = {
  outside_music: "outside the music folder, through a link",
  in_inbox: "in the inbox",
  not_deleted: "couldn't be deleted",
};

const leftFile = (file: LeftFile): string =>
  `${file.path ?? "a file outside the music folder"} (${file.error ?? WHY_LEFT[file.reason]})`;

const replacedGone = (albums: AlbumName[]): string[] =>
  albums.length === 0 ? [] : [`${named(albums)}, which it replaced, is gone`];

function failedDetail(album: Extract<AlbumResult, { result: "failed" }>): string {
  switch (album.failure) {
    case "review_unavailable":
      return "Added to the library, but its review couldn't be shown. It is still in the library";
    case "album_gone":
      return "It had already left the library when you removed it, so none of its files were deleted. They may still be in the music folder";
    case "removal_failed":
      return album.in_library
        ? "Removing it failed. It is still in the library, and none of its files were deleted"
        : `Removed from the library, but not all its files were deleted. Left in the music folder: ${album.files_left.map(leftFile).join(", ")}`;
  }
}

function outcome(album: AlbumResult): Outcome {
  switch (album.result) {
    case "imported":
      return {
        badge: "Imported",
        tone: "success",
        detail: [
          tagsUsed[album.tags],
          ...(album.edited ? ["Edited in its review"] : []),
          formatCount(album.track_count, "track"),
          ...(album.duplicates === null
            ? []
            : [
                album.duplicates.action === "replace"
                  ? `Replaced ${named(album.duplicates.albums)}`
                  : `Kept beside ${named(album.duplicates.albums)}`,
              ]),
        ].join(" · "),
      };
    case "removed":
      return {
        badge: "Removed",
        tone: "neutral",
        detail: [
          "Removed from the library in its review; its originals are still in the inbox",
          ...replacedGone(album.replaced),
        ].join(" · "),
      };
    case "failed":
      return {
        badge: "Failed",
        tone: "danger",
        detail: [failedDetail(album), ...replacedGone(album.replaced)].join(" · "),
      };
    case "skipped_duplicate":
      return {
        badge: "Already in the library",
        tone: "warning",
        detail:
          "Skipped: the library has an album by this artist with this title that wasn't there when you answered",
      };
    case "skipped":
      return { badge: "Skipped", tone: "neutral", detail: "Skipped by your answer" };
    case "not_imported":
      return { badge: "Not imported", tone: "danger", detail: "The import was stopped" };
    case "not_found":
      return {
        badge: "Not found",
        tone: "danger",
        detail:
          "The inbox changed after the import started, and this album was no longer there as you chose it, so you weren't asked about it. Look for it in the inbox again",
      };
  }
}
</script>

<template>
  <Stack v-for="album in albums" :key="album.folders.join('/')" gap="xs">
    <Badge :tone="outcome(album).tone">{{ outcome(album).badge }}</Badge>
    <Text weight="bold">{{ formatFolders(album.folders) }}</Text>
    <Text size="sm" tone="muted">{{ outcome(album).detail }}</Text>
    <LeftOutFiles :files="album.left_out" />
  </Stack>
</template>
