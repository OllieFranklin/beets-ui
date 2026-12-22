<script setup lang="ts">
import Alert from "../components/ui/Alert.vue";
import Cluster from "../components/ui/Cluster.vue";
import Heading from "../components/ui/Heading.vue";
import Page from "../components/ui/Page.vue";
import Stack from "../components/ui/Stack.vue";
import Text from "../components/ui/Text.vue";
import TokenSample from "../components/ui/TokenSample.vue";
import { colors, radii, spaces, textSizes, weights } from "../components/ui/tokens";

// Every kit component in every variant, and every token. Not linked from the
// app: its screenshot test is how a visual change to the kit gets reviewed.
// See engineering/frontend.md.
</script>

<template>
  <Page title="Kit">
    <Stack gap="xl">
      <Stack>
        <Heading :level="2">Colours</Heading>
        <Cluster gap="md">
          <TokenSample v-for="name in colors" :key="name" :token="{ kind: 'color', name }" />
        </Cluster>
      </Stack>

      <Stack>
        <Heading :level="2">Spacing</Heading>
        <Stack gap="sm">
          <TokenSample v-for="name in spaces" :key="name" :token="{ kind: 'space', name }" />
        </Stack>
      </Stack>

      <Stack>
        <Heading :level="2">Radii and shadow</Heading>
        <Cluster gap="md">
          <TokenSample v-for="name in radii" :key="name" :token="{ kind: 'radius', name }" />
          <TokenSample :token="{ kind: 'shadow', name: 'raised' }" />
        </Cluster>
      </Stack>

      <Stack>
        <Heading :level="2">Type</Heading>
        <template v-for="size in textSizes" :key="size">
          <Text v-for="weight in weights" :key="weight" :size="size" :weight="weight">
            Text size {{ size }}, weight {{ weight }}
          </Text>
        </template>
        <Text tone="muted">Muted text</Text>
        <Text status>Status text, announced when it changes</Text>
      </Stack>

      <Stack>
        <Heading :level="2">Headings</Heading>
        <Heading :level="1">Heading level 1</Heading>
        <Heading :level="2">Heading level 2</Heading>
        <Heading :level="3">Heading level 3</Heading>
      </Stack>

      <Stack>
        <Heading :level="2">Alerts</Heading>
        <Alert tone="info">An info alert, for neutral news.</Alert>
        <Alert tone="success">A success alert: the change was saved.</Alert>
        <Alert tone="warning">A warning alert: check this before going on.</Alert>
        <Alert tone="danger">A danger alert: something failed.</Alert>
      </Stack>

      <Stack>
        <Heading :level="2">Stack</Heading>
        <Text tone="muted">Children in a column, with a gap from xs to xl.</Text>
        <Cluster gap="xl">
          <Stack v-for="gap in spaces" :key="gap" :gap="gap">
            <Text size="sm" weight="bold">gap {{ gap }}</Text>
            <TokenSample :token="{ kind: 'color', name: 'accent' }" />
            <TokenSample :token="{ kind: 'color', name: 'accent' }" />
          </Stack>
        </Cluster>
      </Stack>

      <Stack>
        <Heading :level="2">Cluster</Heading>
        <Text tone="muted">Children in a row that wraps, with a gap from xs to xl.</Text>
        <Stack v-for="gap in spaces" :key="gap" gap="xs">
          <Text size="sm" weight="bold">gap {{ gap }}</Text>
          <Cluster :gap="gap">
            <TokenSample v-for="n in 6" :key="n" :token="{ kind: 'color', name: 'accent' }" />
          </Cluster>
        </Stack>
      </Stack>
    </Stack>
  </Page>
</template>
