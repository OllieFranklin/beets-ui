<script setup lang="ts">
import { reactive, ref } from "vue";

import ActionBar from "../components/ui/ActionBar.vue";
import Alert from "../components/ui/Alert.vue";
import Badge from "../components/ui/Badge.vue";
import Button from "../components/ui/Button.vue";
import ChoiceList from "../components/ui/ChoiceList.vue";
import Cluster from "../components/ui/Cluster.vue";
import ConfirmDialog from "../components/ui/ConfirmDialog.vue";
import Disclosure from "../components/ui/Disclosure.vue";
import Heading from "../components/ui/Heading.vue";
import Link from "../components/ui/Link.vue";
import Page from "../components/ui/Page.vue";
import SiteHeader from "../components/ui/SiteHeader.vue";
import Stack from "../components/ui/Stack.vue";
import Table from "../components/ui/Table.vue";
import type { Change, Column } from "../components/ui/table";
import Text from "../components/ui/Text.vue";
import TextField from "../components/ui/TextField.vue";
import TokenSample from "../components/ui/TokenSample.vue";
import Tree from "../components/ui/Tree.vue";
import { colors, radii, spaces, textSizes, weights } from "../components/ui/tokens";

// Every kit component in every variant, and every token. Not linked from the
// app: its screenshot test is how a visual change to the kit gets reviewed.
// See engineering/frontend.md.

type SampleRow = { id: number; name: string; note: string | null; count: string };

const sampleColumns: Column<SampleRow>[] = [
  { label: "Name", value: (row) => row.name },
  { label: "Note", value: (row) => row.note },
  { label: "Count", value: (row) => row.count, numeric: true },
];

type SampleChange = { id: number; name: string; value: string | null | Change };

const changeColumns: Column<SampleChange>[] = [
  { label: "Name", value: (row) => row.name },
  { label: "Value", value: (row) => row.value },
];

type SampleEntry = { id: number; name: string; text: string; count: string };

const sampleEntries = reactive<SampleEntry[]>([
  { id: 1, name: "A row", text: "Some typed text", count: "4" },
  { id: 2, name: "A row with an empty cell", text: "", count: "12" },
]);

const entryColumns: Column<SampleEntry>[] = [
  { label: "Name", value: (row) => row.name },
  {
    label: "Text",
    edit: {
      text: (row) => row.text,
      input: (row, text) => {
        row.text = text;
      },
      name: (row) => `Text of ${row.name}`,
    },
  },
  {
    label: "Count",
    numeric: true,
    edit: {
      text: (row) => row.count,
      input: (row, text) => {
        row.count = text;
      },
      name: (row) => `Count of ${row.name}`,
    },
  },
];

type SampleFolder = { name: string; choosable: boolean; folders: SampleFolder[] };

const sampleFolders: SampleFolder[] = [
  {
    name: "A folder that can be chosen",
    choosable: true,
    folders: [
      { name: "One that can't", choosable: false, folders: [] },
      { name: "Another that can't", choosable: false, folders: [] },
    ],
  },
  { name: "Another that can be chosen", choosable: true, folders: [] },
];

// The first folder starts chosen, so the page shows how a chosen item looks.
const chosenFolder = ref<SampleFolder | undefined>(sampleFolders[0]);

const sampleOptions = [
  { key: "first", name: "An option that is chosen", note: "With a line of detail" },
  { key: "second", name: "Another option", note: "With a line of detail" },
];
const chosenOption = ref<string | undefined>("first");

// Closed until its button opens it; the screenshot test opens it.
const confirming = ref(false);
const typedText = ref("Some typed text");
const emptyText = ref("");
const disabledText = ref("Text that can't be changed");
const numericText = ref("1994");

const sampleRows: SampleRow[] = [
  { id: 1, name: "A short value", note: "Text", count: "4:44" },
  { id: 2, name: "A row with no note", note: null, count: "12:03" },
  {
    id: 3,
    name: "A long value that wraps onto more lines on a narrow screen, and on a wide one too",
    note: "More text",
    count: "1:02:05",
  },
];

const sampleChanges: SampleChange[] = [
  { id: 1, name: "A value kept", value: "Kept" },
  { id: 2, name: "A value changed", value: { before: "Before", after: "After" } },
  { id: 3, name: "A value added", value: { before: null, after: "Added" } },
  { id: 4, name: "A value removed", value: { before: "Removed", after: null } },
];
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
        <Heading :level="2">Buttons</Heading>
        <Cluster gap="md">
          <Button>A button</Button>
          <Button disabled>A disabled button</Button>
          <Button variant="secondary">A secondary button</Button>
          <Button variant="secondary" disabled>A disabled secondary button</Button>
          <Button variant="danger">A danger button</Button>
          <Button variant="danger" disabled>A disabled danger button</Button>
        </Cluster>
      </Stack>

      <Stack>
        <Heading :level="2">Confirm dialog</Heading>
        <Text tone="muted">Asks before an action that can't be undone. It starts on Cancel.</Text>
        <Button variant="secondary" @click="confirming = true">Open the confirm dialog</Button>
        <ConfirmDialog
          v-model:open="confirming"
          title="Delete the sample?"
          confirm-label="Delete it"
        >
          <Text>What the action does, and why it can't be undone.</Text>
        </ConfirmDialog>
      </Stack>

      <Stack>
        <Heading :level="2">Text fields</Heading>
        <TextField v-model="typedText" label="A text field" />
        <TextField v-model="emptyText" label="An empty text field" />
        <TextField v-model="disabledText" label="A disabled text field" disabled />
        <TextField v-model="numericText" label="A numeric text field" numeric />
      </Stack>

      <Stack>
        <Heading :level="2">Badges</Heading>
        <Cluster gap="md">
          <Badge>Neutral</Badge>
          <Badge tone="success">Success</Badge>
          <Badge tone="warning">Warning</Badge>
          <Badge tone="danger">Danger</Badge>
        </Cluster>
      </Stack>

      <Stack>
        <Heading :level="2">Choice list</Heading>
        <Text tone="muted">One option is chosen; a button elsewhere acts on it.</Text>
        <ChoiceList
          v-slot="{ item }"
          v-model:chosen="chosenOption"
          label="Sample choices"
          :items="sampleOptions"
          :item-key="(option) => option.key"
        >
          <Text weight="bold">{{ item.name }}</Text>
          <Text size="sm" tone="muted">{{ item.note }}</Text>
        </ChoiceList>
      </Stack>

      <Stack>
        <Heading :level="2">Action bar</Heading>
        <Text tone="muted">
          Kept in view at the bottom of the window: the ways out, then the forward action.
        </Text>
        <!-- In a Stack of its own, so the sticky bar has nowhere to move to over the text above. -->
        <Stack>
          <ActionBar>
            <template #start>
              <Button variant="secondary">A way out</Button>
            </template>
            <template #end>
              <Button>The forward action</Button>
            </template>
          </ActionBar>
        </Stack>
      </Stack>

      <Stack>
        <Heading :level="2">Site header</Heading>
        <SiteHeader name="beets-ui">
          <template #links>
            <Link to="/kit">This page</Link>
            <Link to="/">Another page</Link>
          </template>
          <Text size="sm" tone="muted">What every page shows beside the links</Text>
        </SiteHeader>
      </Stack>

      <Stack>
        <Heading :level="2">Links</Heading>
        <Cluster gap="md">
          <Link to="/kit">A link to the page being shown</Link>
          <Link to="/">A link to another page</Link>
        </Cluster>
      </Stack>

      <Stack>
        <Heading :level="2">Disclosure</Heading>
        <Disclosure summary="Closed: its content is hidden until opened">
          <Text>Content</Text>
        </Disclosure>
      </Stack>

      <Stack>
        <Heading :level="2">Tree</Heading>
        <Text tone="muted">
          One item can be chosen; items that can't be chosen can still be opened and closed.
        </Text>
        <Tree
          v-slot="{ item, choosable }"
          v-model:chosen="chosenFolder"
          label="Sample tree"
          :items="sampleFolders"
          :item-key="(folder) => folder.name"
          :children="(folder) => folder.folders"
          :choosable="(folder) => folder.choosable"
        >
          <Text :tone="choosable ? 'default' : 'muted'">{{ item.name }}</Text>
        </Tree>
      </Stack>

      <Stack>
        <Heading :level="2">Table</Heading>
        <Text tone="muted">
          Columns on a wide screen, a block per row on a narrow one. A missing value is a dash.
        </Text>
        <Table
          label="Sample table"
          :columns="sampleColumns"
          :rows="sampleRows"
          :row-key="(row) => row.id"
        />
        <Text tone="muted">
          A short table draws every row in the page's flow, so several fit on a page. A change shows
          both values, the new one bold, and is marked.
        </Text>
        <Table
          short
          label="Sample short table"
          :columns="changeColumns"
          :rows="sampleChanges"
          :row-key="(row) => row.id"
        />
        <Text tone="muted">
          A short table's column can be of cells to type into, each named by its column and row.
        </Text>
        <Table
          short
          label="Sample table to type into"
          :columns="entryColumns"
          :rows="sampleEntries"
          :row-key="(row) => row.id"
        />
        <Table
          short
          disabled
          label="Sample table to type into, disabled"
          :columns="entryColumns"
          :rows="sampleEntries"
          :row-key="(row) => row.id"
        />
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
