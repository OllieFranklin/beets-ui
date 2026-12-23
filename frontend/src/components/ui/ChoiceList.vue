<script setup lang="ts" generic="Item">
import { RadioGroupIndicator, RadioGroupItem, RadioGroupRoot } from "reka-ui";

// Options shown as cards, of which one is chosen, such as the releases an
// album could be. It is a WAI-ARIA radio group (Reka UI's): Tab reaches the
// chosen option, the arrow keys move and choose, and a click chooses. The
// page decides what each card shows, through the default slot; choosing
// does nothing else, so a separate button acts on the choice.
const { label, items, itemKey, disabled } = defineProps<{
  /** The group's accessible name. */
  label: string;
  items: Item[];
  /** A key unique among the items: what `v-model:chosen` holds. */
  itemKey: (item: Item) => string;
  disabled?: boolean;
}>();
const chosen = defineModel<string | undefined>("chosen");

// Reka UI types the value as any value an option could hold; here every
// option's value is its key.
const choose = (value: unknown): void => {
  if (typeof value === "string") {
    chosen.value = value;
  }
};
defineSlots<{ default: (props: { item: Item }) => unknown }>();

const itemClasses =
  "flex w-full cursor-pointer items-start gap-sm rounded-md border border-border bg-surface-raised px-md py-sm text-left text-md text-text hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-60 aria-checked:border-accent aria-checked:ring-2 aria-checked:ring-accent";
</script>

<template>
  <RadioGroupRoot
    :model-value="chosen"
    class="flex flex-col gap-sm"
    :aria-label="label"
    :disabled="disabled"
    @update:model-value="choose"
  >
    <RadioGroupItem
      v-for="item in items"
      :key="itemKey(item)"
      :class="itemClasses"
      :value="itemKey(item)"
    >
      <span
        class="mt-xs flex size-md shrink-0 items-center justify-center rounded-md border border-text-muted"
        aria-hidden="true"
      >
        <RadioGroupIndicator class="size-sm rounded-sm bg-accent" />
      </span>
      <span class="flex flex-col gap-xs wrap-anywhere">
        <slot :item="item" />
      </span>
    </RadioGroupItem>
  </RadioGroupRoot>
</template>
