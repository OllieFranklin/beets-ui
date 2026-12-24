<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { formatCount } from "../format";
import type {
  AlbumQuestion,
  Answer,
  Candidate,
  DuplicateChoice,
  KeptCandidates,
} from "../queries/imports";
import DuplicateChoiceView from "./DuplicateChoice.vue";
import LeftOutFiles from "./LeftOutFiles.vue";
import MatchDetail from "./MatchDetail.vue";
import ReleaseSearch from "./ReleaseSearch.vue";
import ActionBar from "./ui/ActionBar.vue";
import Alert from "./ui/Alert.vue";
import Button from "./ui/Button.vue";
import ChoiceList from "./ui/ChoiceList.vue";
import ConfirmDialog from "./ui/ConfirmDialog.vue";
import Heading from "./ui/Heading.vue";
import Stack from "./ui/Stack.vue";
import Text from "./ui/Text.vue";

// The album an import waits on, and the answers to it. Its releases and its
// files' own tags are options, of which one is chosen, with what it would
// store shown below them, and Add to library is the one forward action, on
// the chosen option. Skipping the album and
// stopping the import are the ways out, apart from it. Below them, the album
// can be looked up again. While an answer is being sent, or the album is
// being looked up again (`lookingUp`), `answering` stops another being given.
//
// When the chosen option would duplicate albums already in the library, they
// are shown next to it, and Add to library waits until replacing them or
// keeping both is chosen. Replacing deletes their files, so it is confirmed
// first; cancelling sends nothing.
const { question, answering, lookingUp } = defineProps<{
  question: AlbumQuestion;
  answering: boolean;
  lookingUp?: boolean;
}>();
const emit = defineEmits<{ answer: [answer: Answer] }>();

type Option = { key: string; candidate: Candidate | null; index: number };

const OWN_TAGS = "own";

const options = computed((): Option[] => [
  ...question.candidates.map((candidate, index) => ({
    key: `candidate-${String(index)}`,
    candidate,
    index,
  })),
  { key: OWN_TAGS, candidate: null, index: -1 },
]);

// The best release starts chosen, or the files' own tags when there is none,
// and again for each album that waits, and whenever its releases change.
const firstChoice = (): string => options.value[0]?.key ?? OWN_TAGS;
const chosen = ref<string | undefined>(firstChoice());
// Two sources, not one array, which would be new, and so changed, with every
// new question, such as after a search that found nothing.
watch([() => question.album, () => question.revision], () => {
  chosen.value = firstChoice();
});

// How a release was found, when it wasn't by looking the album up.
const origins = {
  lookup: null,
  search: "Found by your search",
  release_id: "Found by its release ID",
} satisfies Record<Candidate["origin"], string | null>;

function keptMessage(kept: KeptCandidates): string {
  const what = kept.answer === "search" ? "Your search" : "That release ID";
  switch (kept.reason) {
    case "nothing_found":
      return `${what} found no release, so the releases offered before are still shown.`;
    case "lookup_failed":
      return `${what} couldn't be looked up (${kept.lookup_error ?? "unknown error"}), so the releases offered before are still shown. Try again later.`;
    case "no_audio":
      return "Rescanning found no file that can be imported in the album's folders, so the album is shown as it was.";
  }
}

// What to do with the chosen option's duplicates. Each option has its own,
// so choosing another starts again with nothing chosen, and so does a new
// revision, whose option of the same key may be another release. A
// confirmation still open closes too: confirming it would send an answer
// about an album or an option it never asked about, such as when another tab
// answered first.
const duplicateChoice = ref<DuplicateChoice | undefined>();
const confirmingReplace = ref(false);
watch([() => question.album, () => question.revision, chosen], () => {
  duplicateChoice.value = undefined;
  confirmingReplace.value = false;
});

function title(candidate: Candidate): string {
  return `${candidate.artist ?? "Unknown artist"} – ${candidate.album ?? "Unknown album"}`;
}

// What tells releases apart. Year, tracks and source are always given; the
// rest only when the release has them.
function details(candidate: Candidate): string {
  return [
    candidate.year === null ? "No year" : String(candidate.year),
    formatCount(candidate.track_count, "track"),
    candidate.label,
    candidate.country,
    candidate.media,
    candidate.catalog_number,
    candidate.data_source ?? "Unknown source",
  ]
    .filter((detail) => detail !== null)
    .join(" · ");
}

const chosenOption = computed(() => options.value.find(({ key }) => key === chosen.value));

const duplicates = computed(() => {
  const option = chosenOption.value;
  if (option === undefined) {
    return [];
  }
  return option.candidate?.duplicates ?? question.own_tags_duplicates;
});

const canAdd = computed(
  () =>
    chosenOption.value !== undefined &&
    (duplicates.value.length === 0 || duplicateChoice.value !== undefined),
);

function send(): void {
  const option = chosenOption.value;
  if (option === undefined) {
    return;
  }
  const action = duplicateChoice.value;
  const decided =
    duplicates.value.length === 0 || action === undefined ? {} : { duplicate_action: action };
  emit(
    "answer",
    option.candidate === null
      ? { action: "as_is", album: question.album, revision: question.revision, ...decided }
      : {
          action: "apply",
          album: question.album,
          revision: question.revision,
          candidate: option.index,
          ...decided,
        },
  );
}

function addToLibrary(): void {
  if (duplicates.value.length > 0 && duplicateChoice.value === "replace") {
    confirmingReplace.value = true;
    return;
  }
  send();
}

function names(): string {
  return duplicates.value.map((album) => `${album.album_artist} – ${album.album}`).join(", ");
}
</script>

<template>
  <Stack>
    <Stack gap="xs">
      <Heading :level="2">{{ question.folders.join(", ") }}</Heading>
      <LeftOutFiles :files="question.left_out" />
    </Stack>
    <Alert tone="info">
      Nothing has been written yet. Choose the release these files are, or their own tags, then add
      the album to the library. Once it's added, you review its tags, and can still remove it.
    </Alert>
    <Alert v-if="question.lookup_error !== null" tone="warning">
      Looking the album up failed ({{ question.lookup_error }}), so no releases are offered. Its
      files' own tags can still be used, or skip it and import it again later.
    </Alert>
    <Text v-else-if="question.candidates.length === 0">No release was found for this album.</Text>
    <Alert v-if="question.kept !== null" tone="warning">
      {{ keptMessage(question.kept) }}
      <LeftOutFiles
        v-if="question.kept.answer === 'rescan'"
        :files="question.kept.left_out"
        summary="found"
      />
    </Alert>
    <ChoiceList
      v-slot="{ item }"
      v-model:chosen="chosen"
      label="Releases, best match first"
      :items="options"
      :item-key="(option) => option.key"
      :disabled="answering"
    >
      <template v-if="item.candidate !== null">
        <Text weight="bold">{{ item.candidate.match.toFixed(1) }}% match</Text>
        <Text>{{ title(item.candidate) }}</Text>
        <Text size="sm" tone="muted">{{ details(item.candidate) }}</Text>
        <Text v-if="origins[item.candidate.origin] !== null" size="sm" weight="bold">
          {{ origins[item.candidate.origin] }}
        </Text>
      </template>
      <template v-else>
        <Text weight="bold">The files' own tags</Text>
        <Text size="sm" tone="muted">
          Don't use a release: add the album with the tags its files already have.
        </Text>
      </template>
    </ChoiceList>
    <Stack v-if="chosenOption !== undefined" gap="sm">
      <Text weight="bold">
        {{
          chosenOption.candidate === null
            ? "Adding the album with its files' own tags changes nothing:"
            : "Adding the album with this release would store:"
        }}
      </Text>
      <MatchDetail
        :detail="chosenOption.candidate?.detail ?? question.own_tags"
        :penalties="chosenOption.candidate?.penalties ?? null"
      />
    </Stack>
    <Stack v-if="chosenOption !== undefined && duplicates.length > 0" gap="sm">
      <Heading :level="3">Already in the library</Heading>
      <DuplicateChoiceView
        v-model:chosen="duplicateChoice"
        :existing="duplicates"
        :detail="chosenOption.candidate?.detail ?? question.own_tags"
        :formats="question.formats"
        :disabled="answering"
      />
    </Stack>
    <ConfirmDialog
      v-model:open="confirmingReplace"
      :title="`Replace ${names()}?`"
      confirm-label="Replace and add"
      @confirm="send"
    >
      <Text>
        {{
          duplicates.length === 1
            ? "The album already in the library will be removed, and its files deleted"
            : "The albums already in the library will be removed, and their files deleted"
        }}
        from the music folder. They can't be brought back.
      </Text>
    </ConfirmDialog>
    <ActionBar>
      <template #start>
        <Button
          variant="secondary"
          :disabled="answering"
          @click="emit('answer', { action: 'skip', album: question.album })"
        >
          Skip this album
        </Button>
        <Button
          variant="secondary"
          :disabled="answering"
          @click="emit('answer', { action: 'stop', album: question.album })"
        >
          Stop the import
        </Button>
      </template>
      <template #end>
        <Text v-if="lookingUp" status>Looking the album up again…</Text>
        <Text v-else-if="answering" status>Sending the answer…</Text>
        <Button :disabled="answering || !canAdd" @click="addToLibrary"> Add to library </Button>
      </template>
    </ActionBar>
    <!-- Keyed by the album, so what was typed for one isn't there for the next. -->
    <ReleaseSearch
      :key="question.album"
      :album="question.album"
      :answering="answering"
      @answer="emit('answer', $event)"
    />
  </Stack>
</template>
