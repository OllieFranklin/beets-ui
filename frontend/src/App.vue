<script setup lang="ts">
import { RouterView } from "vue-router";

import ServerVersion from "./components/ServerVersion.vue";
import Link from "./components/ui/Link.vue";
import SiteHeader from "./components/ui/SiteHeader.vue";
</script>

<template>
  <SiteHeader name="beets-ui">
    <template #links>
      <Link to="/">Library</Link>
      <Link to="/inbox">Inbox</Link>
      <Link to="/import">Import</Link>
    </template>
    <ServerVersion />
  </SiteHeader>
  <RouterView />
</template>
