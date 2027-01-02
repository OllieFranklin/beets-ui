<script setup lang="ts">
import { computed } from "vue";

import AlbumResults from "../components/AlbumResults.vue";
import ImportQuestion from "../components/ImportQuestion.vue";
import ImportReview from "../components/ImportReview.vue";
import InterruptedReport from "../components/InterruptedReport.vue";
import LeftOutFiles from "../components/LeftOutFiles.vue";
import Alert from "../components/ui/Alert.vue";
import Heading from "../components/ui/Heading.vue";
import Link from "../components/ui/Link.vue";
import Page from "../components/ui/Page.vue";
import Stack from "../components/ui/Stack.vue";
import Text from "../components/ui/Text.vue";
import { formatChosen } from "../format";
import { ApiError, errorMessage } from "../queries/errors";
import {
  type AlbumQuestion,
  type AlbumReview,
  type Answer,
  type ImportStatus,
  useAnswerImport,
  useImport,
} from "../queries/imports";

// The current or last import, as the server reports it, and the answers to
// the album it waits on: its question, or once it is saved, its review. The status is polled while the import runs
// (queries/imports.ts), and fetched again after each answer.
const status = useImport();
const answer = useAnswerImport();

type View =
  | { kind: "loading" }
  | { kind: "failed"; message: string }
  | { kind: "none" }
  | { kind: "loaded"; status: ImportStatus };

const view = computed((): View => {
  const data = status.data.value;
  const error = status.error.value;
  if (data === null) {
    return { kind: "none" };
  }
  if (data !== undefined) {
    return { kind: "loaded", status: data };
  }
  return error === null ? { kind: "loading" } : { kind: "failed", message: errorMessage(error) };
});

// Why the status couldn't be loaded again, while the last one is shown.
const refetchFailure = computed((): string | null => {
  const error = status.error.value;
  return error === null || status.data.value === undefined ? null : errorMessage(error);
});

type Busy = "looking_up" | "editing";

// The album asked about: waiting for an answer, or, after one, being looked
// up again or having its edits applied, when it is shown as it was with no
// answer allowed.
const asked = computed((): { question: AlbumQuestion; busy: Busy | null } | null => {
  const shown = view.value;
  if (shown.kind !== "loaded") {
    return null;
  }
  const current = shown.status;
  if (current.status === "waiting") {
    return { question: current.question, busy: null };
  }
  if (current.status === "running" && current.looking_up !== null) {
    return { question: current.looking_up, busy: "looking_up" };
  }
  if (current.status === "running" && current.editing !== null) {
    return { question: current.editing, busy: "editing" };
  }
  return null;
});

// The album in its review, or whose edits are being saved after it, when its
// review is shown as it was with no answer allowed.
const reviewed = computed((): { review: AlbumReview; saving: boolean } | null => {
  const shown = view.value;
  if (shown.kind !== "loaded") {
    return null;
  }
  const current = shown.status;
  if (current.status === "reviewing") {
    return { review: current.review, saving: false };
  }
  return current.status === "running" && current.saving !== null
    ? { review: current.saving, saving: true }
    : null;
});

const refusal = computed((): string | null => {
  const error = answer.error.value;
  if (error === null) {
    return null;
  }
  const message = errorMessage(error);
  // The API refuses an answer before changing anything, but that says only
  // that this Remove changed nothing: the album may have been removed in
  // another tab, or kept by a restart, after which the page shows no import.
  const refused = error instanceof ApiError && error.failure.kind === "api";
  return refused && answer.variables.value?.action === "remove"
    ? `${message} This request changed nothing. Check the library to see whether the album is still there.`
    : message;
});

// Whether the refused answer was edits to the question still shown, whose
// editor is then still open to show the refusal. Edits to an earlier one
// are refused because the question moved on, which closed the editor, so
// the refusal is shown above with the others.
const editRefused = computed((): boolean => {
  const sent = answer.variables.value;
  const question = asked.value?.question;
  return (
    sent?.action === "edit_own_tags" &&
    question !== undefined &&
    sent.album === question.album &&
    sent.revision === question.revision
  );
});

// Whether the import has yet to end.
const inProgress = (shown: ImportStatus): boolean =>
  shown.status === "running" || shown.status === "waiting" || shown.status === "reviewing";

function send(given: Answer): void {
  answer.mutate(given);
}
</script>

<template>
  <Page title="Import">
    <Text v-if="view.kind === 'loading'" status>Loading the import…</Text>
    <Alert v-else-if="view.kind === 'failed'" tone="danger">{{ view.message }}</Alert>
    <template v-else-if="view.kind === 'none'">
      <Alert v-if="refusal !== null" tone="danger">{{ refusal }}</Alert>
      <Text>No import has run since beets-ui started.</Text>
      <Text>Choose albums to import in the <Link to="/inbox">inbox</Link>.</Text>
    </template>
    <template v-else>
      <Alert v-if="refetchFailure !== null" tone="warning">{{ refetchFailure }}</Alert>
      <Alert v-if="refusal !== null && !editRefused" tone="danger">{{ refusal }}</Alert>

      <template v-if="view.status.status === 'interrupted'">
        <Alert tone="warning">
          beets-ui restarted while an import was saving this album, so it was cleaned up.
        </Alert>
        <InterruptedReport :album="view.status.interrupted" />
      </template>

      <template v-else>
        <!-- One question for both, so what was typed into it survives a lookup. -->
        <template v-if="asked !== null">
          <Text v-if="asked.busy === 'looking_up'">
            Importing {{ formatChosen(view.status.chosen) }}: this album is being looked up again.
          </Text>
          <Text v-else-if="asked.busy === 'editing'">
            Importing {{ formatChosen(view.status.chosen) }}: your edits to this album are being
            applied.
          </Text>
          <Text v-else
            >Importing {{ formatChosen(view.status.chosen) }}: this album waits for an answer.</Text
          >
          <ImportQuestion
            :question="asked.question"
            :answering="asked.busy !== null || answer.isPending.value"
            :busy="asked.busy"
            :edit-refusal="editRefused ? refusal : null"
            @answer="send"
          />
        </template>
        <!-- One review for both, so edits survive a save that fails. -->
        <template v-else-if="reviewed !== null">
          <Text
            >Importing {{ formatChosen(view.status.chosen) }}: this album has been added. Review
            it.</Text
          >
          <ImportReview
            :key="reviewed.review.album"
            :review="reviewed.review"
            :saving="reviewed.saving"
            :answering="reviewed.saving || answer.isPending.value"
            @answer="send"
          />
        </template>
        <Text v-else-if="view.status.status === 'running'" status>
          Importing {{ formatChosen(view.status.chosen) }}: looking up or saving an album…
        </Text>
        <Alert v-else-if="view.status.status === 'finished'" tone="success">
          The import of {{ formatChosen(view.status.chosen) }} has finished.
        </Alert>
        <Alert v-else-if="view.status.status === 'stopped'" tone="info">
          The import of {{ formatChosen(view.status.chosen) }} was stopped. Albums imported before
          it stay in the library.
        </Alert>
        <template v-else-if="view.status.status === 'failed'">
          <Alert tone="danger">
            The import of {{ formatChosen(view.status.chosen) }} failed. Details:
            {{ view.status.message }}
          </Alert>
          <Stack v-if="view.status.interrupted !== null" gap="sm">
            <Heading :level="2">The album being saved</Heading>
            <InterruptedReport :album="view.status.interrupted" />
          </Stack>
        </template>

        <Stack>
          <Heading :level="2">
            {{ inProgress(view.status) ? "Finished so far" : "Albums" }}
          </Heading>
          <Text v-if="view.status.albums.length === 0" tone="muted">No album has finished.</Text>
          <AlbumResults :albums="view.status.albums" />
          <LeftOutFiles :files="view.status.left_out" summary="in no album" />
        </Stack>
      </template>

      <Text v-if="!inProgress(view.status)">
        To import more, choose albums in the <Link to="/inbox">inbox</Link>.
      </Text>
    </template>
  </Page>
</template>
