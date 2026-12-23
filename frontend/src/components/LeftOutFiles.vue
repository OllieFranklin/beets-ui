<script setup lang="ts">
import { formatCount, leftOutReasons } from "../format";
import type { LeftOutFile } from "../queries/inbox";
import Disclosure from "./ui/Disclosure.vue";
import Text from "./ui/Text.vue";

// Files an import leaves out, each with why, collapsed under how many there
// are and `summary`, such as "1 file left out". Nothing when there are none.
const { files, summary = "left out" } = defineProps<{ files: LeftOutFile[]; summary?: string }>();
</script>

<template>
  <Disclosure v-if="files.length > 0" :summary="`${formatCount(files.length, 'file')} ${summary}`">
    <Text v-for="file in files" :key="file.path" size="sm">
      {{ file.path }}: {{ leftOutReasons[file.reason] }}
    </Text>
  </Disclosure>
</template>
