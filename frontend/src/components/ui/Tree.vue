<script setup lang="ts" generic="Item extends Record<string, unknown>">
import { TreeItem, TreeRoot } from "reka-ui";
import { computed } from "vue";

// A tree of items, such as folders, to tick any number of. It is a WAI-ARIA
// tree (Reka UI's): Up and Down move, Right and Left open and close, Enter or
// Space ticks, and a click ticks; a click on an item's arrow opens or closes
// it. Ticking an item ticks every item at or below it that can be ticked, or
// unticks them if all were; an item with only some of them ticked shows as
// partly ticked. An item with none still moves focus and opens, so what is
// below it can be reached. Every item starts open.
const { label, items, itemKey, children, tickable } = defineProps<{
  /** The tree's accessible name. */
  label: string;
  items: Item[];
  /** A key unique among all the items: what `v-model:ticked` holds. */
  itemKey: (item: Item) => string;
  children: (item: Item) => Item[];
  /** Whether the item itself can be ticked, rather than only those below it. */
  tickable: (item: Item) => boolean;
}>();
/** The keys of the ticked items, of those that can be ticked themselves. */
const ticked = defineModel<string[]>("ticked", { required: true });
defineSlots<{ default: (props: { item: Item; canTick: boolean }) => unknown }>();

type Ticks = "none" | "some" | "all";

// Reka UI marks an item with children as expandable; an empty list counts.
const childrenOf = (item: Item): Item[] | undefined => {
  const found = children(item);
  return found.length === 0 ? undefined : found;
};

const allItems = (list: Item[]): Item[] =>
  list.flatMap((item) => [item, ...allItems(children(item))]);

// For each item, the keys ticking it ticks: of every item at or below it
// that can be ticked.
const ticksOf = computed((): Map<string, string[]> => {
  const found = new Map<string, string[]>();
  const collect = (item: Item): string[] => {
    const own = tickable(item) ? [itemKey(item)] : [];
    const keys = [...own, ...children(item).flatMap(collect)];
    found.set(itemKey(item), keys);
    return keys;
  };
  items.forEach(collect);
  return found;
});

const tickedKeys = computed(() => new Set(ticked.value));

const keysOf = (item: Item): string[] => ticksOf.value.get(itemKey(item)) ?? [];

const ticksAt = (item: Item): Ticks => {
  const keys = keysOf(item);
  const count = keys.filter((key) => tickedKeys.value.has(key)).length;
  if (count === 0) {
    return "none";
  }
  return count === keys.length ? "all" : "some";
};

// What Reka UI shows as selected; `aria-checked` adds the partly ticked.
const fullyTicked = computed(() => allItems(items).filter((item) => ticksAt(item) === "all"));

// Ticking is done here rather than by Reka UI, which would count items that
// can't be ticked.
const tick = (item: Item, event: Event): void => {
  event.preventDefault();
  const keys = keysOf(item);
  if (keys.length === 0) {
    return;
  }
  const others = ticked.value.filter((key) => !keys.includes(key));
  ticked.value = ticksAt(item) === "all" ? others : [...others, ...keys];
};

// Reka UI opens or closes an item on any click. One that ticks an item
// doesn't: only its arrow, and the keys, do.
const toggle = (item: Item, event: CustomEvent<{ originalEvent: Event }>): void => {
  if (event.detail.originalEvent.type === "click" && keysOf(item).length > 0) {
    event.preventDefault();
  }
};

const ariaChecked = { none: "false", some: "mixed", all: "true" } as const satisfies Record<
  Ticks,
  string
>;

const marks = { none: "", some: "–", all: "✓" } as const satisfies Record<Ticks, string>;

const itemClasses =
  "flex cursor-pointer items-start gap-xs rounded-sm px-sm py-xs text-md text-text hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent data-selected:bg-surface";

const boxClasses = {
  none: "border-text-muted bg-surface-raised",
  some: "border-accent bg-surface-raised text-accent",
  all: "border-accent bg-accent text-surface-raised",
} satisfies Record<Ticks, string>;
</script>

<template>
  <TreeRoot
    v-slot="{ flattenItems }"
    multiple
    :model-value="fullyTicked"
    class="flex flex-col gap-xs rounded-md border border-border bg-surface-raised p-sm"
    :aria-label="label"
    :items="items"
    :get-key="itemKey"
    :get-children="childrenOf"
    :default-expanded="allItems(items).map(itemKey)"
  >
    <TreeItem
      v-for="entry in flattenItems"
      v-slot="{ isExpanded, handleToggle }"
      :key="entry._id"
      :class="itemClasses"
      :value="entry.value"
      :level="entry.level"
      :aria-checked="keysOf(entry.value).length > 0 ? ariaChecked[ticksAt(entry.value)] : undefined"
      @select="tick(entry.value, $event)"
      @toggle="toggle(entry.value, $event)"
    >
      <span v-for="step in entry.level - 1" :key="step" class="w-md shrink-0" aria-hidden="true" />
      <span class="w-md shrink-0 text-center" aria-hidden="true" @click.stop="handleToggle()">
        {{ entry.hasChildren ? (isExpanded ? "▾" : "▸") : "" }}
      </span>
      <span
        v-if="keysOf(entry.value).length > 0"
        class="mt-xs flex size-md shrink-0 items-center justify-center rounded-sm border text-sm font-bold"
        :class="boxClasses[ticksAt(entry.value)]"
        aria-hidden="true"
      >
        {{ marks[ticksAt(entry.value)] }}
      </span>
      <slot :item="entry.value" :can-tick="keysOf(entry.value).length > 0" />
    </TreeItem>
  </TreeRoot>
</template>
