<script setup lang="ts">
import type { InterruptedAlbum } from "../queries/imports";
import Stack from "./ui/Stack.vue";
import Text from "./ui/Text.vue";
import { formatFolder } from "../format";

// An album an import left half-imported, and its cleanup: which album, what
// to import again, and what may be left in the music folder
// (engineering/importing.md, Interrupted imports).
const { album } = defineProps<{ album: InterruptedAlbum }>();

function name(interrupted: InterruptedAlbum): string {
  const { album_artist, album: title } = interrupted;
  return album_artist === null || title === null
    ? "An album Beets hadn't added to the library yet"
    : `${album_artist} – ${title}`;
}
</script>

<template>
  <Stack gap="sm">
    <Text weight="bold">{{ name(album) }}</Text>
    <Text v-if="album.cleanup === 'done'">
      beets-ui removed it from the library, with the files it had copied into the music folder.
    </Text>
    <Text v-else>
      Cleaning it up failed, so it may still be in the library. Details: {{ album.message }}
    </Text>
    <Stack v-if="album.replaced.length > 0" gap="xs">
      <Text>
        It was replacing these albums, which Beets had begun removing. Their files in the music
        folder are deleted, or partly deleted, and can't be brought back:
      </Text>
      <Text v-for="replaced in album.replaced" :key="replaced.album_id" size="sm">
        {{ replaced.album_artist }} – {{ replaced.album }}
      </Text>
    </Stack>
    <Stack v-if="album.folders.length > 0" gap="xs">
      <Text>To import it again, import its folders in the inbox:</Text>
      <Text v-for="folder in album.folders" :key="folder" size="sm">{{
        formatFolder(folder)
      }}</Text>
    </Stack>
    <Text v-else>
      beets-ui couldn't read its record, so its folders in the inbox aren't known.
    </Text>
    <Stack v-if="album.leftover_folders.length > 0" gap="xs">
      <Text>
        These folders in the music folder may hold a copy cut off half-way. They were left as they
        are:
      </Text>
      <Text v-for="folder in album.leftover_folders" :key="folder" size="sm">{{ folder }}</Text>
    </Stack>
  </Stack>
</template>
