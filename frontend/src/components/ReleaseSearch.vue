<script setup lang="ts">
import { computed, ref } from "vue";

import type { Answer } from "../queries/imports";
import Button from "./ui/Button.vue";
import Heading from "./ui/Heading.vue";
import Stack from "./ui/Stack.vue";
import Text from "./ui/Text.vue";
import TextField from "./ui/TextField.vue";

// Ways to find the release when it isn't among the candidates: a search by
// artist and album, a MusicBrainz link or ID, and reading the files again
// after changing them on disk. Each looks the album up again; a search needs
// both an artist and an album. While `answering`, nothing can be sent.
const { album, answering } = defineProps<{ album: number; answering: boolean }>();
const emit = defineEmits<{ answer: [answer: Answer] }>();

const artist = ref("");
const title = ref("");
const releaseId = ref("");

const canSearch = computed(
  () => !answering && artist.value.trim() !== "" && title.value.trim() !== "",
);
const canLookUp = computed(() => !answering && releaseId.value.trim() !== "");

function search(): void {
  if (canSearch.value) {
    emit("answer", {
      action: "search",
      album,
      search_artist: artist.value.trim(),
      search_album: title.value.trim(),
    });
  }
}

function lookUp(): void {
  if (canLookUp.value) {
    emit("answer", { action: "release_id", album, release_id: releaseId.value.trim() });
  }
}
</script>

<template>
  <Stack>
    <Heading :level="3">Not the right release?</Heading>
    <Stack gap="sm">
      <Text>Search MusicBrainz by artist and album.</Text>
      <TextField v-model="artist" label="Artist" :disabled="answering" @enter="search" />
      <TextField v-model="title" label="Album" :disabled="answering" @enter="search" />
      <Button variant="secondary" :disabled="!canSearch" @click="search">Search</Button>
    </Stack>
    <Stack gap="sm">
      <TextField
        v-model="releaseId"
        label="MusicBrainz release link or ID"
        :disabled="answering"
        @enter="lookUp"
      />
      <Button variant="secondary" :disabled="!canLookUp" @click="lookUp">Look up</Button>
    </Stack>
    <Stack gap="sm">
      <Text>Changed the files on disk while the album waited? Read them again.</Text>
      <Button
        variant="secondary"
        :disabled="answering"
        @click="emit('answer', { action: 'rescan', album })"
      >
        Rescan files
      </Button>
    </Stack>
  </Stack>
</template>
