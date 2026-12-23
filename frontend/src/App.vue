<script setup lang="ts">
import { RouterView } from "vue-router";

import ServerVersion from "./components/ServerVersion.vue";
import SiteHeader from "./components/ui/SiteHeader.vue";
</script>

<template>
  <SiteHeader name="beets-ui">
    <ServerVersion />
  </SiteHeader>
  <RouterView />
</template>
