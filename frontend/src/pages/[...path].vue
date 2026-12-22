<script setup lang="ts">
import { useRoute } from "vue-router";

import Page from "../components/ui/Page.vue";
import Text from "../components/ui/Text.vue";

// Any path no other page matches.
const route = useRoute("/[...path]");
</script>

<template>
  <Page title="Page not found">
    <Text>There is no page at {{ route.path }}.</Text>
  </Page>
</template>
