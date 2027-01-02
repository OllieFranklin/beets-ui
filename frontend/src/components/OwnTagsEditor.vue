<script setup lang="ts">
import { computed, reactive, ref } from "vue";

import type {
  AlbumTagEdits,
  EditOwnTagsAnswer,
  FileChange,
  MatchDetail,
  TrackTagEdits,
} from "../queries/imports";
import Alert from "./ui/Alert.vue";
import Button from "./ui/Button.vue";
import Cluster from "./ui/Cluster.vue";
import Heading from "./ui/Heading.vue";
import Stack from "./ui/Stack.vue";
import Table from "./ui/Table.vue";
import type { Column } from "./ui/table";
import Text from "./ui/Text.vue";
import TextField from "./ui/TextField.vue";

// Editing the files' own tags of the album waiting, before it is added: the
// album artist, album and year, and each track's disc, number, title and
// artist. It starts with the values the album would be added with now
// (`detail`, the question's own tags), and saving sends only the values
// changed, as an `edit_own_tags` answer for the question's `album` and
// `revision`. Saving with nothing changed, or cancelling, sends nothing and
// emits `close`. A number that isn't a whole number is shown as a problem,
// and stops saving; the server checks the rest, and its `refusal` is shown
// here. While `answering`, nothing can be typed or saved.
const { detail, album, revision, answering, refusal } = defineProps<{
  detail: MatchDetail;
  album: number;
  revision: number;
  answering: boolean;
  refusal: string | null;
}>();
const emit = defineEmits<{ answer: [answer: EditOwnTagsAnswer]; close: [] }>();

type TrackDraft = { title: string; artist: string; track: string; disc: string };
type Row = { file: FileChange; draft: TrackDraft };

const textOf = (value: string | number | null): string => (value === null ? "" : String(value));

// The values the album would be added with now. The editor is opened afresh
// for each revision, so they are read once.
function albumValue(tag: "albumartist" | "album" | "year"): string | null {
  return detail.album_tags.find((change) => change.tag === tag)?.after ?? null;
}
const current = {
  albumartist: albumValue("albumartist"),
  album: albumValue("album"),
  year: albumValue("year"),
};

const albumArtist = ref(textOf(current.albumartist));
const albumTitle = ref(textOf(current.album));
const year = ref(textOf(current.year));

function trackRows(): Row[] {
  return detail.files.map((file) => ({
    file,
    draft: {
      title: textOf(file.title.after),
      artist: textOf(file.artist.after),
      track: textOf(file.track.after),
      disc: textOf(file.disc.after),
    },
  }));
}
const rows: Row[] = reactive(trackRows());

// A number as typed: null when empty, or undefined when it isn't a whole number.
function number(text: string): number | null | undefined {
  const trimmed = text.trim();
  if (trimmed === "") {
    return null;
  }
  return /^\d+$/.test(trimmed) ? Number(trimmed) : undefined;
}

const problems = computed((): string[] => {
  const found: string[] = [];
  if (number(year.value) === undefined) {
    found.push("The year must be a whole number, or empty.");
  }
  for (const { file, draft } of rows) {
    for (const [tag, text] of [
      ["disc number", draft.disc],
      ["track number", draft.track],
    ] as const) {
      if (number(text) === undefined) {
        found.push(`The ${tag} of ${file.path} must be a whole number, or empty.`);
      }
    }
  }
  return found;
});

// Text is changed if it differs from the text the editor started with, spaces
// and all, and sent without the spaces around it, as the server stores it. A
// file's tag with spaces around it is left alone unless it is edited.
const textChanged = (text: string, now: string | null): boolean => text !== (now ?? "");

function numberChanged(text: string, now: number | null): number | null | undefined {
  const typed = number(text);
  return typed === undefined || typed === now ? undefined : typed;
}

function albumEdits(): AlbumTagEdits {
  const edits: AlbumTagEdits = {};
  if (textChanged(albumArtist.value, current.albumartist)) {
    edits.albumartist = albumArtist.value.trim();
  }
  if (textChanged(albumTitle.value, current.album)) {
    edits.album = albumTitle.value.trim();
  }
  const newYear = numberChanged(year.value, current.year === null ? null : Number(current.year));
  if (newYear !== undefined) {
    edits.year = newYear;
  }
  return edits;
}

function trackEdits({ file, draft }: Row): TrackTagEdits {
  const edits: TrackTagEdits = {};
  if (textChanged(draft.title, file.title.after)) {
    edits.title = draft.title.trim();
  }
  if (textChanged(draft.artist, file.artist.after)) {
    edits.artist = draft.artist.trim();
  }
  const track = numberChanged(draft.track, file.track.after);
  if (track !== undefined) {
    edits.track = track;
  }
  const disc = numberChanged(draft.disc, file.disc.after);
  if (disc !== undefined) {
    edits.disc = disc;
  }
  return edits;
}

function save(): void {
  if (problems.value.length > 0) {
    return;
  }
  const albumTags = albumEdits();
  const tracks: Record<string, TrackTagEdits> = {};
  for (const row of rows) {
    const edits = trackEdits(row);
    if (Object.keys(edits).length > 0) {
      tracks[row.file.path] = edits;
    }
  }
  if (Object.keys(albumTags).length === 0 && Object.keys(tracks).length === 0) {
    emit("close");
    return;
  }
  emit("answer", {
    action: "edit_own_tags",
    album,
    revision,
    ...(Object.keys(albumTags).length > 0 ? { album_tags: albumTags } : {}),
    ...(Object.keys(tracks).length > 0 ? { tracks } : {}),
  });
}

const columns: Column<Row>[] = [
  { label: "File", value: (row) => row.file.path },
  {
    label: "Disc",
    numeric: true,
    edit: {
      text: (row) => row.draft.disc,
      input: (row, text) => {
        row.draft.disc = text;
      },
      name: (row) => `Disc of ${row.file.path}`,
    },
  },
  {
    label: "Track",
    numeric: true,
    edit: {
      text: (row) => row.draft.track,
      input: (row, text) => {
        row.draft.track = text;
      },
      name: (row) => `Track of ${row.file.path}`,
    },
  },
  {
    label: "Title",
    edit: {
      text: (row) => row.draft.title,
      input: (row, text) => {
        row.draft.title = text;
      },
      name: (row) => `Title of ${row.file.path}`,
    },
  },
  {
    label: "Artist",
    edit: {
      text: (row) => row.draft.artist,
      input: (row, text) => {
        row.draft.artist = text;
      },
      name: (row) => `Artist of ${row.file.path}`,
    },
  },
];
</script>

<template>
  <Stack>
    <Heading :level="3">Edit the files' own tags</Heading>
    <Text>
      The files in the inbox aren't changed. Saved edits are shown below, and written to the album's
      copies when it's added to the library.
    </Text>
    <Alert v-if="refusal !== null" tone="danger">{{ refusal }}</Alert>
    <Alert v-if="problems.length > 0" tone="warning">
      <Text v-for="problem in problems" :key="problem">{{ problem }}</Text>
    </Alert>
    <TextField v-model="albumArtist" label="Album artist" :disabled="answering" />
    <TextField v-model="albumTitle" label="Album title" :disabled="answering" />
    <TextField v-model="year" label="Year" numeric :disabled="answering" />
    <Table
      short
      label="The tracks' tags"
      :columns="columns"
      :rows="rows"
      :row-key="(row) => row.file.path"
      :disabled="answering"
    />
    <Cluster>
      <Button :disabled="answering || problems.length > 0" @click="save">Save edits</Button>
      <Button variant="secondary" :disabled="answering" @click="emit('close')">Cancel</Button>
    </Cluster>
  </Stack>
</template>
