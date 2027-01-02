<script setup lang="ts">
import { computed, reactive, ref } from "vue";

import { formatCount, formatFolders, formatTagValue } from "../format";
import type {
  AlbumName,
  AlbumReview,
  Answer,
  EditableTag,
  KeepAnswer,
  ReviewedTrack,
} from "../queries/imports";
import { type Drafts, editsFrom, problemsIn } from "../review-edits";
import ReviewTags from "./ReviewTags.vue";
import ActionBar from "./ui/ActionBar.vue";
import Alert from "./ui/Alert.vue";
import Button from "./ui/Button.vue";
import Cluster from "./ui/Cluster.vue";
import ConfirmDialog from "./ui/ConfirmDialog.vue";
import Heading from "./ui/Heading.vue";
import Stack from "./ui/Stack.vue";
import Text from "./ui/Text.vue";

// An album the import has just added to the library, waiting in its review:
// every tag before (the inbox original) and now (the library copy), the
// album's first and then each track's, with what changed marked. Unchanged
// tags are hidden until asked for. Tags can be edited, and the edits are held
// here until Keep sends them, so a save that fails loses none: then the same
// review comes back. Keep is the forward action; Remove from library sits
// apart from it, and is confirmed first, because it deletes the copies.
// Cancelling sends nothing. While an answer is being sent, or its edits
// saved (`saving`), `answering` stops another being given. The page mounts
// it afresh for each album, which drops the last one's edits and closes its
// confirmation.
const { review, answering, saving } = defineProps<{
  review: AlbumReview;
  answering: boolean;
  saving: boolean;
}>();
const emit = defineEmits<{ answer: [answer: Answer] }>();

const showUnchanged = ref(false);
const confirmingRemove = ref(false);

// The text typed for each tag edited, by the track's path, or ALBUM.
const ALBUM = "";
const drafts = reactive(new Map<string, Map<string, string>>());

const draftsOf = (owner: string): Drafts => drafts.get(owner) ?? new Map<string, string>();

function edit(owner: string, tag: string, text: string | null): void {
  const own = new Map(draftsOf(owner));
  if (text === null) {
    own.delete(tag);
  } else {
    own.set(tag, text);
  }
  drafts.set(owner, own);
}

const unsaved = computed(() => [...drafts.values()].reduce((sum, own) => sum + own.size, 0));

const albumTags = computed(() => review.editable.filter((tag) => tag.level === "album"));
const trackTags = computed(() => review.editable.filter((tag) => tag.level === "track"));
const editableOf = (owner: string): EditableTag[] =>
  owner === ALBUM ? albumTags.value : trackTags.value;

const hasProblems = computed(() =>
  [...drafts].some(([owner, own]) => problemsIn(own, editableOf(owner)).length > 0),
);

// What is in a copy that can't be read is unknown, so no tag can be edited.
const copyUnread = computed(() => review.tracks.some((track) => track.copy_error !== null));

// The album's tags its tracks disagree on, each with its different values: no
// one value to show, but editing one sets it on every track.
const differing = computed(() => {
  const read = review.tracks.filter((track) => track.original_error === null);
  const agreed = new Set(review.tags.map((tag) => tag.tag));
  const found = new Map<string, string>();
  for (const { tag } of albumTags.value) {
    const values = read.map((track) => track.tags.find((each) => each.tag === tag)?.now ?? null);
    if (!agreed.has(tag) && values.some((value) => value !== null)) {
      found.set(
        tag,
        [...new Set(values.map((value) => formatTagValue(value) ?? "none"))].join(" / "),
      );
    }
  }
  return found;
});

/** A track's own tags have one value each. */
const NONE_DIFFER: ReadonlyMap<string, string> = new Map();

const fileName = (track: ReviewedTrack): string => track.path.split("/").at(-1) ?? track.path;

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

function keep(): void {
  const answer: KeepAnswer = { action: "keep", album: review.album };
  const tracks: NonNullable<KeepAnswer["tracks"]> = {};
  for (const [owner, own] of drafts) {
    const edits = editsFrom(own, editableOf(owner));
    if (owner === ALBUM && own.size > 0) {
      answer.album_tags = edits;
    } else if (own.size > 0) {
      tracks[owner] = edits;
    }
  }
  if (Object.keys(tracks).length > 0) {
    answer.tracks = tracks;
  }
  emit("answer", answer);
}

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
      and edit any of them, then keep it, or remove it from the library.
    </Alert>
    <Alert v-if="review.save_error !== null && !saving" tone="danger">
      Your edits couldn't be saved. {{ review.save_error }}
    </Alert>
    <Alert v-if="copyUnread" tone="warning">
      The album's tags can't be edited, because not all its files in the music folder can be read.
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
      <ReviewTags
        v-if="unread < review.tracks.length"
        title="The album's tags"
        label="the album"
        :tags="review.tags"
        :editable="albumTags"
        :differing="differing"
        :drafts="draftsOf(ALBUM)"
        :show-unchanged="showUnchanged"
        :can-edit="!copyUnread"
        :disabled="answering"
        @edit="(tag, text) => edit(ALBUM, tag, text)"
      />
    </Stack>
    <Stack v-for="track in review.tracks" :key="track.path" gap="sm">
      <Heading :level="3">{{ track.path }}</Heading>
      <Text size="sm" tone="muted">From {{ track.original }} in the inbox</Text>
      <Alert v-if="track.original_error !== null" tone="warning">
        Its original in the inbox couldn't be read ({{ track.original_error }}), so no change to its
        tags can be shown, and they can't be edited here.
      </Alert>
      <Alert v-if="track.copy_error !== null" tone="warning">
        Its copy in the music folder couldn't be read ({{ track.copy_error }}), so no change to its
        tags can be shown.
      </Alert>
      <ReviewTags
        v-if="track.original_error === null && track.copy_error === null"
        :title="`Tags of ${track.path}`"
        :label="fileName(track)"
        :tags="track.tags"
        :editable="trackTags"
        :differing="NONE_DIFFER"
        :drafts="draftsOf(track.path)"
        :show-unchanged="showUnchanged"
        :can-edit="!copyUnread"
        :disabled="answering"
        @edit="(tag, text) => edit(track.path, tag, text)"
      />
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
        <Text v-if="saving" status>Saving your edits…</Text>
        <Text v-else-if="answering" status>Sending the answer…</Text>
        <template v-else-if="unsaved > 0">
          <Text>{{ formatCount(unsaved, "unsaved edit") }}</Text>
          <Button variant="secondary" @click="drafts.clear()">Discard edits</Button>
        </template>
        <Button :disabled="answering || hasProblems" @click="keep">
          {{ unsaved > 0 ? "Save edits and keep" : "Keep" }}
        </Button>
      </template>
    </ActionBar>
  </Stack>
</template>
