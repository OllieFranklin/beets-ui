<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";

import Alert from "../components/ui/Alert.vue";
import Badge from "../components/ui/Badge.vue";
import Button from "../components/ui/Button.vue";
import LeftOutFiles from "../components/LeftOutFiles.vue";
import Heading from "../components/ui/Heading.vue";
import Link from "../components/ui/Link.vue";
import Page from "../components/ui/Page.vue";
import Stack from "../components/ui/Stack.vue";
import Text from "../components/ui/Text.vue";
import Tree from "../components/ui/Tree.vue";
import { formatChosen, formatCount, formatFolders } from "../format";
import { errorMessage } from "../queries/errors";
import { useImport, useStartImport } from "../queries/imports";
import { type Inbox, type InboxAlbum, type InboxFolder, useInbox } from "../queries/inbox";

// The inbox as Beets will import it, album by album. Ticking albums, one by
// one or a folder at a time, chooses them, and Import imports them all in one
// import and goes to its page. What an album is, is the server's to say
// (engineering/inbox-listing.md).
const inbox = useInbox();
const startImport = useStartImport();
const current = useImport();
const router = useRouter();
/** The ticked albums, by the folder each starts in, as the API names them. */
const ticked = ref<string[]>([]);

type View =
  | { kind: "loading" }
  | { kind: "failed"; message: string }
  | { kind: "empty" }
  | { kind: "loaded"; inbox: Inbox };

const view = computed((): View => {
  const data = inbox.data.value;
  const error = inbox.error.value;
  if (data !== undefined) {
    return data.albums.length === 0 && data.left_out.length === 0
      ? { kind: "empty" }
      : { kind: "loaded", inbox: data };
  }
  return error === null ? { kind: "loading" } : { kind: "failed", message: errorMessage(error) };
});

/** A row of the tree: a folder, and the album that starts in it, if one does. */
type Row = { key: string; name: string; album: InboxAlbum | null; rows: Row[] };

const startOf = (album: InboxAlbum): string => album.folders[0] ?? "";

const hasAlbum = (row: Row): boolean => row.album !== null || row.rows.some(hasAlbum);

// A folder that starts an album and has other albums below it, such as one
// with loose tracks beside its album folders, gets a row of its own for those
// tracks, so that each album can be ticked without the others.
function rowOf(data: Inbox, folder: InboxFolder): Row {
  const album = folder.album === null ? null : (data.albums[folder.album] ?? null);
  const rows = folder.folders.map((below) => rowOf(data, below));
  // Not a path the API gives: an album's row has its first folder for a key.
  const folderKey = `${folder.path}/`;
  if (album === null) {
    return { key: folderKey, name: folder.name, album, rows };
  }
  const key = startOf(album);
  if (rows.some(hasAlbum)) {
    const own: Row = { key, name: "Tracks in this folder", album, rows: [] };
    return { key: folderKey, name: folder.name, album: null, rows: [own, ...rows] };
  }
  return { key, name: albumRowName(folder, album), album, rows };
}

const rows = computed((): Row[] => {
  const data = inbox.data.value;
  return data === undefined ? [] : data.folders.map((folder) => rowOf(data, folder));
});

// The ticked albums, in the order the import asks about them.
const chosenAlbums = computed((): InboxAlbum[] =>
  (inbox.data.value?.albums ?? []).filter((album) => ticked.value.includes(startOf(album))),
);

const chosenMixed = computed(() => chosenAlbums.value.filter((album) => album.mixed_album_tags));

const chosenTracks = computed(() =>
  chosenAlbums.value.reduce((total, album) => total + album.track_count, 0),
);

type Outcome = { kind: "none" } | { kind: "starting" } | { kind: "refused"; message: string };

const outcome = computed((): Outcome => {
  if (startImport.isPending.value) {
    return { kind: "starting" };
  }
  const error = startImport.error.value;
  return error === null ? { kind: "none" } : { kind: "refused", message: errorMessage(error) };
});

// What an import that is still going is doing, to say so above the inbox.
// Every status is named, so that a new one is a type error until it is.
const going = computed((): string | null => {
  const data = current.data.value;
  if (data === undefined || data === null) {
    return null;
  }
  switch (data.status) {
    case "running":
      return `The import of ${formatChosen(data.chosen)} is running.`;
    case "waiting":
      return `The import of ${formatChosen(data.chosen)} is waiting for an answer about an album.`;
    case "reviewing":
      return `The import of ${formatChosen(data.chosen)} is waiting for the review of an album it added.`;
    case "finished":
    case "stopped":
    case "failed":
    case "interrupted":
      return null;
  }
});

function describe(album: InboxAlbum): string {
  const discs = formatCount(album.disc_count, "disc");
  // Disc folders below the album's row (CD1, CD2) are named here; disc
  // folders beside each other name the row itself (rowName).
  const below = discsBeside(album) ? [] : album.disc_folders;
  const parts = [
    formatCount(album.track_count, "track"),
    album.formats.join(", "),
    below.length === 0 ? discs : `${discs} (${below.map(lastName).join(", ")})`,
  ];
  if (album.left_out.length > 0) {
    parts.push(`${formatCount(album.left_out.length, "file")} left out`);
  }
  return parts.join(" · ");
}

function lastName(path: string): string {
  return path.split("/").at(-1) ?? path;
}

// Whether the album's discs are folders side by side, the first of which is
// the album's row. The server says which folders are discs.
function discsBeside(album: InboxAlbum): boolean {
  return album.folders[0] !== undefined && album.disc_folders.includes(album.folders[0]);
}

// An album whose discs are folders side by side (Set Disc 1, Set Disc 2) is
// one row, named after all of them: the tree leaves out every folder but the
// first (engineering/inbox-listing.md).
function albumRowName(folder: InboxFolder, album: InboxAlbum): string {
  return discsBeside(album) ? album.disc_folders.map(lastName).join(", ") : folder.name;
}

function importChosen(): void {
  startImport.mutate(chosenAlbums.value.map(startOf), {
    onSuccess: () => {
      void router.push("/import");
    },
  });
}
</script>

<template>
  <Page title="Inbox">
    <Alert v-if="going !== null" tone="info">
      {{ going }} <Link to="/import">Go to the import</Link>
    </Alert>
    <Text v-if="view.kind === 'loading'" status>Loading the inbox…</Text>
    <Alert v-else-if="view.kind === 'failed'" tone="danger">{{ view.message }}</Alert>
    <Text v-else-if="view.kind === 'empty'">
      The inbox is empty. Put the albums to import in the folder mounted as /inbox, then reload the
      page.
    </Text>
    <template v-else>
      <Text tone="muted">
        Tick the albums to import, or a folder to tick every album in it. Each album is asked about
        in turn.
      </Text>
      <Tree
        v-slot="{ item, canTick }"
        v-model:ticked="ticked"
        label="Inbox folders"
        :items="rows"
        :item-key="(row) => row.key"
        :children="(row) => row.rows"
        :tickable="(row) => row.album?.name_usable === true"
      >
        <Stack gap="xs">
          <Text :tone="canTick ? 'default' : 'muted'">{{ item.name }}</Text>
          <template v-if="item.album !== null">
            <Text size="sm" tone="muted">Album · {{ describe(item.album) }}</Text>
            <Badge v-if="item.album.mixed_album_tags" tone="warning">Mixed album tags</Badge>
            <Text v-if="!item.album.name_usable" size="sm" tone="muted">
              beets-ui can't import a folder with this name, which isn't valid text: rename it
            </Text>
          </template>
          <Text v-else-if="!hasAlbum(item)" size="sm" tone="muted">No album here</Text>
        </Stack>
      </Tree>
      <LeftOutFiles :files="view.inbox.left_out" summary="in no album" />

      <Stack>
        <Heading :level="2">To import</Heading>
        <Text v-if="chosenAlbums.length === 0">Tick an album above.</Text>
        <template v-else>
          <Text>
            {{ formatCount(chosenAlbums.length, "album") }},
            {{ formatCount(chosenTracks, "track") }}, asked about in this order:
          </Text>
          <Stack v-for="album in chosenAlbums" :key="startOf(album)" gap="xs">
            <Text weight="bold">{{ formatFolders(album.folders) }}</Text>
            <Text size="sm" tone="muted">{{ describe(album) }}</Text>
            <LeftOutFiles :files="album.left_out" />
          </Stack>
        </template>
        <Alert v-if="chosenMixed.length > 0" tone="warning">
          These have tracks whose album tags differ, or are missing. Each is imported as one album,
          so check that its tracks belong together:
          {{ chosenMixed.map((album) => formatFolders(album.folders)).join("; ") }}.
        </Alert>
        <Button
          :disabled="chosenAlbums.length === 0 || outcome.kind === 'starting'"
          @click="importChosen"
        >
          {{
            outcome.kind === "starting"
              ? "Starting the import…"
              : `Import ${formatCount(chosenAlbums.length, "album")}`
          }}
        </Button>
        <Alert v-if="outcome.kind === 'refused'" tone="danger">{{ outcome.message }}</Alert>
      </Stack>
    </template>
  </Page>
</template>
