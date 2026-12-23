<script setup lang="ts">
import { computed, ref } from "vue";

import Alert from "../components/ui/Alert.vue";
import Button from "../components/ui/Button.vue";
import Disclosure from "../components/ui/Disclosure.vue";
import Heading from "../components/ui/Heading.vue";
import Page from "../components/ui/Page.vue";
import Stack from "../components/ui/Stack.vue";
import Text from "../components/ui/Text.vue";
import Tree from "../components/ui/Tree.vue";
import { formatCount, leftOutReasons } from "../format";
import { errorMessage } from "../queries/errors";
import {
  type Inbox,
  type InboxAlbum,
  type InboxFolder,
  type LeftOutFile,
  useInbox,
  useStartImport,
} from "../queries/inbox";

// The inbox as Beets will import it, album by album. Choosing a folder shows
// the albums importing it would import, and Import starts that import. Which
// folders can be imported is the server's to say (engineering/importing.md).
const inbox = useInbox();
const startImport = useStartImport();
const chosen = ref<InboxFolder | undefined>();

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

// The albums the chosen folder would import, in import order.
const chosenAlbums = computed((): InboxAlbum[] => {
  const data = inbox.data.value;
  const folder = chosen.value;
  if (data === undefined || folder === undefined) {
    return [];
  }
  return folder.albums.flatMap((position) => data.albums[position] ?? []);
});

const chosenTracks = computed(() =>
  chosenAlbums.value.reduce((total, album) => total + album.track_count, 0),
);

type Outcome =
  | { kind: "none" }
  | { kind: "starting" }
  | { kind: "started"; folder: string }
  | { kind: "refused"; message: string };

const outcome = computed((): Outcome => {
  if (startImport.isPending.value) {
    return { kind: "starting" };
  }
  const started = startImport.data.value;
  if (started !== undefined) {
    return { kind: "started", folder: started.folder };
  }
  const error = startImport.error.value;
  return error === null ? { kind: "none" } : { kind: "refused", message: errorMessage(error) };
});

function describe(album: InboxAlbum): string {
  const discs = formatCount(album.disc_count, "disc");
  const [first] = album.folders;
  const discFolders = album.folders.filter((path) => path !== first && parentOf(path) === first);
  const parts = [
    formatCount(album.track_count, "track"),
    album.formats.join(", "),
    discFolders.length === 0 ? discs : `${discs} (${discFolders.map(lastName).join(", ")})`,
  ];
  if (album.left_out.length > 0) {
    parts.push(`${formatCount(album.left_out.length, "file")} left out`);
  }
  return parts.join(" · ");
}

function lastName(path: string): string {
  return path.split("/").at(-1) ?? path;
}

// The folder holding a path; the inbox, ".", holds its top folders.
function parentOf(path: string): string {
  const slash = path.lastIndexOf("/");
  return slash === -1 ? "." : path.slice(0, slash);
}

// An album's disc folders are either the folders right below its first
// folder (CD1, CD2), or its first folder and the folders beside it (Set Disc 1,
// Set Disc 2). Beets also adds every folder below a disc folder, such as
// CD1/Scans, to the album's folders; those are not discs.
function siblingDiscs(album: InboxAlbum): string[] {
  const [first] = album.folders;
  if (first === undefined || first === ".") {
    return [];
  }
  return album.folders.filter((path) => parentOf(path) === parentOf(first));
}

function albumAt(data: Inbox, folder: InboxFolder): InboxAlbum | undefined {
  return folder.album === null ? undefined : data.albums[folder.album];
}

// A folder's name in the tree. An album whose discs are sibling folders
// (Set Disc 1, Set Disc 2) is one row, named after all of them: the tree
// leaves out every folder but the first (engineering/inbox-listing.md).
function rowName(data: Inbox, folder: InboxFolder): string {
  const album = albumAt(data, folder);
  const siblings = album === undefined ? [] : siblingDiscs(album);
  return siblings.length > 1 ? siblings.map(lastName).join(", ") : folder.name;
}

// What the tree says about the album that starts at a folder, if one does.
function albumSummary(data: Inbox, folder: InboxFolder): string | null {
  const album = albumAt(data, folder);
  return album === undefined ? null : `Album · ${describe(album)}`;
}

// Why a folder can't be chosen. Importing the whole inbox, ".", is a later
// story, so an album that only the inbox holds can't be imported yet.
function unchoosableReason(data: Inbox, folder: InboxFolder): string {
  const album = albumAt(data, folder);
  if (folder.path === ".") {
    return album === undefined
      ? "Importing the whole inbox isn't possible yet: choose a folder in it"
      : "Importing the whole inbox isn't possible yet: put these tracks in a folder of their own to import them";
  }
  if (album === undefined) {
    return "No album here";
  }
  return folder.path.includes("/")
    ? "Its discs are in separate folders: choose the folder above"
    : "Its discs are in separate folders: put them in a folder of their own to import them";
}

function leftOutLine(file: LeftOutFile): string {
  return `${file.path}: ${leftOutReasons[file.reason]}`;
}

function importChosen(): void {
  const folder = chosen.value;
  if (folder !== undefined) {
    startImport.mutate(folder.path);
  }
}
</script>

<template>
  <Page title="Inbox">
    <Text v-if="view.kind === 'loading'" status>Loading the inbox…</Text>
    <Alert v-else-if="view.kind === 'failed'" tone="danger">{{ view.message }}</Alert>
    <Text v-else-if="view.kind === 'empty'">
      The inbox is empty. Put the albums to import in the folder mounted as /inbox, then reload the
      page.
    </Text>
    <template v-else>
      <Text tone="muted">
        Choose a folder to import every album in it. An album whose discs are side by side in
        folders of their own is one row, and is imported by choosing the folder above it.
      </Text>
      <Tree
        v-slot="{ item, choosable }"
        v-model:chosen="chosen"
        label="Inbox folders"
        :items="view.inbox.folders"
        :item-key="(folder) => folder.path"
        :children="(folder) => folder.folders"
        :choosable="(folder) => folder.importable"
      >
        <Stack gap="xs">
          <Text :tone="choosable ? 'default' : 'muted'">{{ rowName(view.inbox, item) }}</Text>
          <Text v-if="albumSummary(view.inbox, item) !== null" size="sm" tone="muted">
            {{ albumSummary(view.inbox, item) }}
          </Text>
          <Text v-if="!choosable" size="sm" tone="muted">
            {{ unchoosableReason(view.inbox, item) }}
          </Text>
        </Stack>
      </Tree>
      <Disclosure
        v-if="view.inbox.left_out.length > 0"
        :summary="`${formatCount(view.inbox.left_out.length, 'file')} in no album`"
      >
        <Text v-for="file in view.inbox.left_out" :key="file.path" size="sm">
          {{ leftOutLine(file) }}
        </Text>
      </Disclosure>

      <Stack>
        <Heading :level="2">To import</Heading>
        <Text v-if="chosen === undefined">Choose a folder above.</Text>
        <template v-else>
          <Text>
            {{ chosen.path }}: {{ formatCount(chosenAlbums.length, "album") }},
            {{ formatCount(chosenTracks, "track") }}, asked about in this order:
          </Text>
          <Stack v-for="album in chosenAlbums" :key="album.folders.join('/')" gap="xs">
            <Text weight="bold">{{ album.folders.join(", ") }}</Text>
            <Text size="sm" tone="muted">{{ describe(album) }}</Text>
            <Disclosure
              v-if="album.left_out.length > 0"
              :summary="`${formatCount(album.left_out.length, 'file')} left out`"
            >
              <Text v-for="file in album.left_out" :key="file.path" size="sm">
                {{ leftOutLine(file) }}
              </Text>
            </Disclosure>
          </Stack>
        </template>
        <Button
          :disabled="chosen === undefined || outcome.kind === 'starting'"
          @click="importChosen"
        >
          {{ outcome.kind === "starting" ? "Starting the import…" : "Import" }}
        </Button>
        <Alert v-if="outcome.kind === 'started'" tone="success">
          The import of {{ outcome.folder }} has started.
        </Alert>
        <Alert v-else-if="outcome.kind === 'refused'" tone="danger">{{ outcome.message }}</Alert>
      </Stack>
    </template>
  </Page>
</template>
