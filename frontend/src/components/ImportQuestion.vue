<script setup lang="ts">
import { formatCount } from "../format";
import type { AlbumQuestion, Answer, Candidate } from "../queries/imports";
import LeftOutFiles from "./LeftOutFiles.vue";
import Alert from "./ui/Alert.vue";
import Button from "./ui/Button.vue";
import Cluster from "./ui/Cluster.vue";
import Heading from "./ui/Heading.vue";
import Stack from "./ui/Stack.vue";
import Text from "./ui/Text.vue";

// The album an import waits on, and the answers to it: add it with one of
// its releases' tags or with its files' own, skip it, or stop the import.
// While an answer is being sent, `answering` stops another being given.
const { question, answering } = defineProps<{ question: AlbumQuestion; answering: boolean }>();
const emit = defineEmits<{ answer: [answer: Answer] }>();

function title(candidate: Candidate): string {
  return `${candidate.artist ?? "Unknown artist"} – ${candidate.album ?? "Unknown album"}`;
}

function details(candidate: Candidate): string {
  return [
    candidate.year === null ? "No year" : String(candidate.year),
    formatCount(candidate.track_count, "track"),
    `${candidate.match.toFixed(1)}% match`,
    candidate.data_source ?? "Unknown source",
  ].join(" · ");
}
</script>

<template>
  <Stack>
    <Stack gap="xs">
      <Heading :level="2">{{ question.folders.join(", ") }}</Heading>
      <LeftOutFiles :files="question.left_out" />
    </Stack>
    <Alert v-if="question.lookup_error !== null" tone="warning">
      Looking the album up failed ({{ question.lookup_error }}), so no releases are offered. Its
      files' own tags can still be used, or skip it and import it again later.
    </Alert>
    <Text v-else-if="question.candidates.length === 0">No release was found for this album.</Text>
    <Stack v-if="question.candidates.length > 0">
      <Text>Releases, best match first:</Text>
      <Stack v-for="(candidate, index) in question.candidates" :key="index" gap="xs">
        <Heading :level="3">{{ title(candidate) }}</Heading>
        <Text size="sm" tone="muted">{{ details(candidate) }}</Text>
        <Button
          :disabled="answering"
          @click="emit('answer', { action: 'apply', album: question.album, candidate: index })"
        >
          Add to library
        </Button>
      </Stack>
    </Stack>
    <Cluster>
      <Button
        :disabled="answering"
        @click="emit('answer', { action: 'as_is', album: question.album })"
      >
        Use the files' own tags
      </Button>
      <Button
        :disabled="answering"
        @click="emit('answer', { action: 'skip', album: question.album })"
      >
        Skip this album
      </Button>
      <Button
        :disabled="answering"
        @click="emit('answer', { action: 'stop', album: question.album })"
      >
        Stop the import
      </Button>
    </Cluster>
    <Text v-if="answering" status>Sending the answer…</Text>
  </Stack>
</template>
