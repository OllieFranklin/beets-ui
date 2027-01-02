<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { formatCount, formatFolders, formatTagValue } from "../format";
import type { AlbumName, AlbumReview, Answer, TagComparison } from "../queries/imports";
import ActionBar from "./ui/ActionBar.vue";
import Alert from "./ui/Alert.vue";
import Button from "./ui/Button.vue";
import Cluster from "./ui/Cluster.vue";
import ConfirmDialog from "./ui/ConfirmDialog.vue";
import Heading from "./ui/Heading.vue";
import Stack from "./ui/Stack.vue";
import Table from "./ui/Table.vue";
import type { Column } from "./ui/table";
import Text from "./ui/Text.vue";

// An album the import has just added to the library, waiting in its review:
// every tag before (the inbox original) and now (the library copy), the
// album's first and then each track's, with what changed marked. Unchanged
// tags are hidden until asked for. Keep is the forward action; Remove from
// library sits apart from it, and is confirmed first, because it deletes the
// copies. Cancelling sends nothing. While an answer is being sent,
// `answering` stops another being given.
const { review, answering } = defineProps<{ review: AlbumReview; answering: boolean }>();
const emit = defineEmits<{ answer: [answer: Answer] }>();

const showUnchanged = ref(false);
const confirmingRemove = ref(false);
// A confirmation left open closes when another album's review arrives, such
// as when another tab answered first: confirming it would remove an album it
// never asked about.
watch(
  () => review.album,
  () => {
    confirmingRemove.value = false;
  },
);

const changeLabels = {
  unchanged: "unchanged",
  changed: "changed",
  added: "added",
  removed: "removed",
} satisfies Record<TagComparison["change"], string>;

const columns: Column<TagComparison>[] = [
  { label: "Tag", value: (tag) => tag.tag },
  { label: "Before", value: (tag) => formatTagValue(tag.before) },
  { label: "Now", value: (tag) => formatTagValue(tag.now) },
  { label: "Change", value: (tag) => changeLabels[tag.change] },
];

const shown = (tags: TagComparison[]): TagComparison[] =>
  showUnchanged.value ? tags : tags.filter((tag) => tag.change !== "unchanged");

const named = (albums: AlbumName[]): string =>
  albums.map((album) => `${album.album_artist} – ${album.album}`).join(", ");

const title = computed(() => `${review.album_artist} – ${review.album_title}`);

// Tracks either of whose files couldn't be read: no change is worked out for
// them, and they are left out of the album's tags.
const unread = computed(
  () =>
    review.tracks.filter((track) => track.original_error !== null || track.copy_error !== null)
      .length,
);

const replaced = computed((): AlbumName[] =>
  review.duplicates?.action === "replace" ? review.duplicates.albums : [],
);

function remove(): void {
  emit("answer", { action: "remove", album: review.album });
}
</script>

<template>
  <Stack>
    <Stack gap="xs">
      <Heading :level="2">{{ title }}</Heading>
      <Text size="sm" tone="muted">
        {{
          [
            review.release_id === null
              ? "With its files' own tags"
              : `Release ${review.release_id}`,
            formatCount(review.track_count, "track"),
            `From ${formatFolders(review.folders)}`,
          ].join(" · ")
        }}
      </Text>
    </Stack>
    <Alert tone="success">
      This album is now in your library, in {{ review.path }} in the music folder. Check its tags,
      then keep it, or remove it from the library.
    </Alert>
    <Alert v-if="replaced.length > 0" tone="warning">
      It replaced {{ named(replaced) }}, whose files were deleted. Removing this album won't bring
      it back.
    </Alert>
    <Alert v-else-if="review.duplicates !== null" tone="info">
      It was added beside {{ named(review.duplicates.albums) }}, already in the library.
    </Alert>

    <Cluster>
      <Button variant="secondary" @click="showUnchanged = !showUnchanged">
        {{ showUnchanged ? "Hide unchanged tags" : "Show unchanged tags" }}
      </Button>
    </Cluster>

    <Stack gap="sm">
      <Heading :level="3">The album's tags</Heading>
      <Alert v-if="unread > 0 && unread === review.tracks.length" tone="warning">
        No track's files could both be read, so no change to the album's tags can be shown.
      </Alert>
      <Alert v-else-if="unread > 0" tone="warning">
        {{ formatCount(unread, "track") }} couldn't be read, so the album's tags are compared over
        the other tracks only.
      </Alert>
      <Text v-if="unread < review.tracks.length && shown(review.tags).length === 0" tone="muted">
        No tag changed.
      </Text>
      <Table
        v-else-if="shown(review.tags).length > 0"
        short
        label="The album's tags"
        :columns="columns"
        :rows="shown(review.tags)"
        :row-key="(tag) => tag.tag"
      />
    </Stack>
    <Stack v-for="track in review.tracks" :key="track.path" gap="sm">
      <Heading :level="3">{{ track.path }}</Heading>
      <Text size="sm" tone="muted">From {{ track.original }} in the inbox</Text>
      <Alert v-if="track.original_error !== null" tone="warning">
        Its original in the inbox couldn't be read ({{ track.original_error }}), so no change to its
        tags can be shown.
      </Alert>
      <Alert v-if="track.copy_error !== null" tone="warning">
        Its copy in the music folder couldn't be read ({{ track.copy_error }}), so no change to its
        tags can be shown.
      </Alert>
      <template v-if="track.original_error === null && track.copy_error === null">
        <Text v-if="shown(track.tags).length === 0" tone="muted">No tag changed.</Text>
        <Table
          v-else
          short
          :label="`Tags of ${track.path}`"
          :columns="columns"
          :rows="shown(track.tags)"
          :row-key="(tag) => tag.tag"
        />
      </template>
    </Stack>

    <ConfirmDialog
      v-model:open="confirmingRemove"
      :title="`Remove ${title} from the library?`"
      confirm-label="Remove from library"
      @confirm="remove"
    >
      <Text>
        Its copies in the music folder will be deleted. The originals stay in the inbox, so you can
        import it again.
      </Text>
      <Text v-if="replaced.length > 0">
        It replaced {{ named(replaced) }}, which is already gone and won't come back.
      </Text>
    </ConfirmDialog>
    <ActionBar>
      <template #start>
        <Button variant="secondary" :disabled="answering" @click="confirmingRemove = true">
          Remove from library
        </Button>
      </template>
      <template #end>
        <Text v-if="answering" status>Sending the answer…</Text>
        <Button
          :disabled="answering"
          @click="emit('answer', { action: 'keep', album: review.album })"
        >
          Keep
        </Button>
      </template>
    </ActionBar>
  </Stack>
</template>
