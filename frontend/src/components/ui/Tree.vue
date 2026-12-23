<script setup lang="ts" generic="Item extends Record<string, unknown>">
import { TreeItem, TreeRoot } from "reka-ui";

// A tree of items, such as folders, from which one can be chosen. It is a
// WAI-ARIA tree (Reka UI's): Up and Down move, Right and Left open and close,
// Enter or Space chooses, and a click chooses and opens or closes. An item
// that can't be chosen still moves focus and opens, so what is below it can
// be reached; only choosing it is refused. Every item starts open.
const { label, items, itemKey, children, choosable } = defineProps<{
  /** The tree's accessible name. */
  label: string;
  items: Item[];
  /** A key unique among all the items. */
  itemKey: (item: Item) => string;
  children: (item: Item) => Item[];
  choosable: (item: Item) => boolean;
}>();
const chosen = defineModel<Item | undefined>("chosen");
defineSlots<{
  default: (props: { item: Item; chosen: boolean; choosable: boolean }) => unknown;
}>();

// Reka UI marks an item with children as expandable; an empty list counts.
const childrenOf = (item: Item): Item[] | undefined => {
  const found = children(item);
  return found.length === 0 ? undefined : found;
};

const allKeys = (list: Item[]): string[] =>
  list.flatMap((item) => [itemKey(item), ...allKeys(children(item))]);

// The tree shows `chosen`, and choosing is done here rather than by Reka UI,
// so that an item that can't be chosen never is.
const choose = (item: Item, event: Event): void => {
  event.preventDefault();
  if (choosable(item)) {
    chosen.value = item;
  }
};

const itemClasses =
  "flex cursor-pointer items-start gap-xs rounded-sm px-sm py-xs text-md text-text hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent data-selected:bg-surface data-selected:ring-2 data-selected:ring-accent";
</script>

<template>
  <TreeRoot
    v-slot="{ flattenItems }"
    :model-value="chosen"
    class="flex flex-col gap-xs rounded-md border border-border bg-surface-raised p-sm"
    :aria-label="label"
    :items="items"
    :get-key="itemKey"
    :get-children="childrenOf"
    :default-expanded="allKeys(items)"
  >
    <TreeItem
      v-for="entry in flattenItems"
      v-slot="{ isExpanded, isSelected }"
      :key="entry._id"
      :class="itemClasses"
      :value="entry.value"
      :level="entry.level"
      @select="choose(entry.value, $event)"
    >
      <span v-for="step in entry.level - 1" :key="step" class="w-md shrink-0" aria-hidden="true" />
      <span class="w-md shrink-0 text-center" aria-hidden="true">
        {{ entry.hasChildren ? (isExpanded ? "▾" : "▸") : "" }}
      </span>
      <slot :item="entry.value" :chosen="isSelected" :choosable="choosable(entry.value)" />
    </TreeItem>
  </TreeRoot>
</template>
