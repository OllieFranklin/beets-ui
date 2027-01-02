<script setup lang="ts">
import { computed } from "vue";

import { albumTagLabels, formatLength, penaltyLabel } from "../format";
import type {
  AlbumTagChange,
  FileChange,
  MatchDetail,
  Penalty,
  ReleaseTrack,
} from "../queries/imports";
import Heading from "./ui/Heading.vue";
import Stack from "./ui/Stack.vue";
import Table from "./ui/Table.vue";
import type { Change, Column } from "./ui/table";
import Text from "./ui/Text.vue";

// What adding the album with one option would store: the penalties behind a
// release's match, the album's tags, which file becomes which track, and the
// tracks and files left without each other. Changed values are marked. The
// files' own tags have no penalties (`penalties` is null) and change nothing.
const { detail, penalties } = defineProps<{
  detail: MatchDetail;
  penalties: Penalty[] | null;
}>();

// A value an option changes is shown as the change, and one it keeps as itself.
function shown(change: {
  before: string | null;
  after: string | null;
  changed: boolean;
}): string | null | Change {
  return change.changed ? { before: change.before, after: change.after } : change.after;
}

const numberText = (value: number | null): string | null => (value === null ? null : String(value));

function shownNumber(change: { before: number | null; after: number | null; changed: boolean }) {
  return shown({
    before: numberText(change.before),
    after: numberText(change.after),
    changed: change.changed,
  });
}

const penaltyColumns: Column<Penalty>[] = [
  { label: "Penalty", value: (penalty) => penaltyLabel(penalty.name) },
  { label: "Points off the match", value: (penalty) => penalty.value.toFixed(1), numeric: true },
];

const tagColumns: Column<AlbumTagChange>[] = [
  { label: "Tag", value: (tag) => albumTagLabels[tag.tag] },
  { label: "Value", value: (tag) => shown(tag) },
];

const fileColumns: Column<FileChange>[] = [
  { label: "File", value: (file) => file.path },
  {
    label: "Disc",
    value: (file) => shownNumber(file.disc),
    numeric: true,
  },
  {
    label: "Track",
    value: (file) => shownNumber(file.track),
    numeric: true,
  },
  {
    label: "Title",
    value: (file) => shown(file.title),
  },
  {
    label: "Artist",
    value: (file) => shown(file.artist),
  },
  { label: "Length", value: (file) => formatLength(file.length), numeric: true },
];

// The release's lengths are shown only for a release, and only if it gives them.
const columns = computed((): Column<FileChange>[] =>
  detail.files.some((file) => file.track_length !== null)
    ? [
        ...fileColumns,
        {
          label: "Release's length",
          value: (file) => (file.track_length === null ? null : formatLength(file.track_length)),
          numeric: true,
        },
      ]
    : fileColumns,
);

const trackColumns: Column<ReleaseTrack>[] = [
  {
    label: "Disc",
    value: (track) => numberText(track.disc),
    numeric: true,
  },
  {
    label: "Track",
    value: (track) => numberText(track.track),
    numeric: true,
  },
  { label: "Title", value: (track) => track.title },
  {
    label: "Length",
    value: (track) => (track.length === null ? null : formatLength(track.length)),
    numeric: true,
  },
];

const trackKey = (track: ReleaseTrack): string =>
  `${String(track.disc)}-${String(track.track)}-${track.title ?? ""}`;
</script>

<template>
  <Stack>
    <Stack v-if="penalties !== null" gap="sm">
      <Heading :level="3">Why it matches as it does</Heading>
      <Text v-if="penalties.length === 0">A perfect match: nothing counts against it.</Text>
      <Table
        v-else
        short
        label="Penalties, largest first"
        :columns="penaltyColumns"
        :rows="penalties"
        :row-key="(penalty) => penalty.name"
      />
    </Stack>
    <Stack gap="sm">
      <Heading :level="3">The album's tags</Heading>
      <Table
        short
        label="The album's tags"
        :columns="tagColumns"
        :rows="detail.album_tags"
        :row-key="(tag) => tag.tag"
      />
    </Stack>
    <Stack gap="sm">
      <Heading :level="3">Files and the tracks they become</Heading>
      <Table
        short
        label="Files and the tracks they become"
        :columns="columns"
        :rows="detail.files"
        :row-key="(file) => file.path"
      />
    </Stack>
    <Stack v-if="detail.tracks_without_file.length > 0" gap="sm">
      <Heading :level="3">Tracks on the release with no file</Heading>
      <Table
        short
        label="Tracks on the release with no file"
        :columns="trackColumns"
        :rows="detail.tracks_without_file"
        :row-key="trackKey"
      />
    </Stack>
    <Stack v-if="detail.files_without_track.length > 0" gap="sm">
      <Heading :level="3">Files the release has no track for</Heading>
      <Text>These aren't imported with this release.</Text>
      <Text v-for="path in detail.files_without_track" :key="path" size="sm">{{ path }}</Text>
    </Stack>
  </Stack>
</template>
