<script setup lang="ts">
import { computed, ref } from "vue";

import { formatTagValue } from "../format";
import type { EditableTag, TagComparison } from "../queries/imports";
import { type Drafts, problemsIn } from "../review-edits";
import Alert from "./ui/Alert.vue";
import Button from "./ui/Button.vue";
import Cluster from "./ui/Cluster.vue";
import Table from "./ui/Table.vue";
import type { Column } from "./ui/table";
import Text from "./ui/Text.vue";

// The tags of an album in its review, or of one of its tracks: before, now,
// and what changed. Unchanged tags are shown only with `showUnchanged`.
// Editing shows every tag that can be edited, with or without a value, and a
// field for each. What is typed is held by the review (`drafts`), which is
// told of each change through `edit`: with the text, or with null once it is
// back to the value the tag has now. Edits not yet saved stay shown when
// editing is done.
const { title, label, tags, editable, differing, drafts, showUnchanged, canEdit, disabled } =
  defineProps<{
    /** The table's accessible name. */
    title: string;
    /** Whose tags they are, such as "the album", to name each field and button. */
    label: string;
    tags: readonly TagComparison[];
    /** The tags that can be edited here. */
    editable: readonly EditableTag[];
    /** The values of each of the album's tags its tracks disagree on, which `tags` leaves out. */
    differing: ReadonlyMap<string, string>;
    drafts: Drafts;
    showUnchanged: boolean;
    canEdit: boolean;
    /** Stops typing, such as while the edits are saved. */
    disabled: boolean;
  }>();
const emit = defineEmits<{ edit: [tag: string, text: string | null] }>();

const editing = ref(false);

type Row = { tag: string; before: string | null; now: string; change: string | null };

const changeLabels = {
  unchanged: "unchanged",
  changed: "changed",
  added: "added",
  removed: "removed",
} satisfies Record<TagComparison["change"], string>;

const compared = computed(() => new Map(tags.map((tag) => [tag.tag, tag])));

/** The text of a tag's value now: what its field starts with. */
function current(tag: string): string {
  return differing.get(tag) ?? formatTagValue(compared.value.get(tag)?.now ?? null) ?? "";
}

function row(tag: string): Row {
  const comparison = compared.value.get(tag);
  const draft = drafts.get(tag);
  const unsaved = draft === undefined ? undefined : "edited, not saved";
  return {
    tag,
    before: differing.has(tag)
      ? "differs between tracks"
      : formatTagValue(comparison?.before ?? null),
    now: draft ?? current(tag),
    change: unsaved ?? (comparison === undefined ? null : changeLabels[comparison.change]),
  };
}

const rows = computed((): Row[] => {
  if (editing.value && canEdit) {
    return editable.map((tag) => row(tag.tag));
  }
  const shown = tags
    .filter((tag) => showUnchanged || tag.change !== "unchanged" || drafts.has(tag.tag))
    .map((tag) => tag.tag);
  const added = [...drafts.keys()].filter((tag) => !compared.value.has(tag));
  return [...shown, ...added].sort().map(row);
});

const problems = computed(() => problemsIn(drafts, editable));

const columns = computed((): Column<Row>[] => [
  { label: "Tag", value: ({ tag }) => tag },
  { label: "Before", value: ({ before }) => before },
  editing.value && canEdit
    ? {
        label: "Now",
        edit: {
          text: ({ now }) => now,
          input: ({ tag }, text) => {
            emit("edit", tag, text === current(tag) ? null : text);
          },
          name: ({ tag }) => `${tag} of ${label}`,
        },
      }
    : { label: "Now", value: ({ now }) => (now === "" ? null : now) },
  { label: "Change", value: ({ change }) => change },
]);
</script>

<template>
  <Cluster v-if="canEdit">
    <Button variant="secondary" @click="editing = !editing">
      {{ editing ? `Done editing ${label}` : `Edit the tags of ${label}` }}
    </Button>
  </Cluster>
  <Text v-if="canEdit && editing" size="sm" tone="muted">
    Empty a field to clear its tag. Separate the values of a list, such as genres, with "; ", and
    type yes or no for comp. Changing artist or albumartist also sets artists or albumartists,
    unless you change that too. albumtype, mb_artistid and mb_albumartistid are the first value of
    albumtypes, mb_artistids and mb_albumartistids: changing one changes that value in the other,
    and clearing it clears the whole list.
  </Text>
  <Alert v-if="problems.length > 0" tone="warning">
    <Text v-for="problem in problems" :key="problem">{{ problem }}</Text>
  </Alert>
  <Text v-if="rows.length === 0" tone="muted">No tag changed.</Text>
  <Table
    v-else
    short
    :label="title"
    :columns="columns"
    :rows="rows"
    :row-key="({ tag }) => tag"
    :disabled="disabled"
  />
</template>
