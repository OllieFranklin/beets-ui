<script setup lang="ts" generic="Row">
import { useWindowVirtualizer } from "@tanstack/vue-virtual";
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef } from "vue";

import { inputClasses } from "./field";
import type { CellEdit, Change, Column } from "./table";

// A table of text, for any number of rows. Only the rows near the visible
// ones are in the DOM: the page scrolls as usual, and rows are placed as it
// does. So it is built from ARIA roles, not <table>, and tells assistive
// technology the full row count and each row's place in it. A `short` table,
// of a few dozen rows at most, draws every row in the page's flow instead,
// so several can sit on one page.
//
// Wide screens show columns. Narrow screens show each row as a block, one
// cell per line, labelled with its column. A cell with no value (null) is
// shown the same way everywhere: a muted dash, read as "none". A change is
// shown as before → after, each side like any other value, the after value
// bold, followed by the word "changed", so colour is never the only sign.
//
// A short table's column can be of cells to type into (`edit`), such as the
// tags of an album's tracks. Each is named by its column and row, so it can
// be told apart without its header. `disabled` stops typing into them.
//
// The only style bindings in the kit are here: the virtualizer's computed
// pixel positions, which no token expresses. See engineering/kit-rules.md#limits.

const { label, columns, rows, rowKey, short, disabled } = defineProps<{
  /** The table's accessible name. */
  label: string;
  columns: readonly Column<Row>[];
  rows: readonly Row[];
  /** A value unique to each row, for keeping rows apart as the list changes. */
  rowKey: (row: Row) => string | number;
  /** A few dozen rows at most: every row is drawn, in the page's flow. */
  short?: boolean;
  /** Stops typing into the cells of an `edit` column. */
  disabled?: boolean;
}>();

function typed(edit: CellEdit<Row>, row: Row, event: Event): void {
  if (event.target instanceof HTMLInputElement) {
    edit.input(row, event.target.value);
  }
}

// Rows are measured once drawn; this is only where measuring starts.
const estimatedRowHeight = 48;

// Each drawn row is absolutely positioned. With no offsets set, it starts at
// the body's top left, and its transform moves it down to its place.

// Rows drawn beyond each edge of the screen, so fast scrolling shows no gaps.
const overscan = 10;

const body = useTemplateRef<HTMLElement>("body");

// How far the table's body is from the top of the page. The virtualizer
// places rows by the window's scroll position, so it needs this offset; it
// changes when anything above the table changes height.
const scrollMargin = ref(0);

function measureScrollMargin(): void {
  if (body.value !== null) {
    scrollMargin.value = body.value.getBoundingClientRect().top + window.scrollY;
  }
}

let resizeObserver: ResizeObserver | undefined;

onMounted(() => {
  measureScrollMargin();
  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver(measureScrollMargin);
    resizeObserver.observe(document.body);
  }
});

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
});

const virtualizer = useWindowVirtualizer(
  computed(() => ({
    // A short table draws every row itself, and never scrolls the window.
    enabled: !short,
    count: short ? 0 : rows.length,
    estimateSize: () => estimatedRowHeight,
    overscan,
    scrollMargin: scrollMargin.value,
    getItemKey: (index: number) => {
      const row = rows[index];
      return row === undefined ? index : rowKey(row);
    },
  })),
);

const drawnRows = computed(() =>
  short
    ? rows.map((row, index) => ({ index, start: 0, row, key: rowKey(row) }))
    : virtualizer.value.getVirtualItems().flatMap(({ index, start }) => {
        const row = rows[index];
        return row === undefined ? [] : [{ index, start, row, key: rowKey(row) }];
      }),
);

function measure(element: unknown): void {
  if (!short && element instanceof Element) {
    virtualizer.value.measureElement(element);
  }
}

const rowClasses = (isShort: boolean | undefined) =>
  isShort === true
    ? "flex w-full flex-col gap-xs border-b border-border px-md py-sm last:border-b-0 wide:flex-row wide:gap-md wide:py-xs"
    : "absolute flex w-full flex-col gap-xs border-b border-border px-md py-sm wide:flex-row wide:gap-md wide:py-xs";

// On a narrow screen the headers are hidden from view but stay in the
// accessibility tree. `not-sr-only` also resets padding, so it goes on the
// row group and the padding on the row.
const headerGroupClasses = "sr-only wide:not-sr-only";

const headerRowClasses = "flex gap-md border-b border-border px-md py-xs";

const cellClasses = (numeric: boolean | undefined) =>
  numeric === true
    ? "flex gap-sm wide:block wide:flex-1 wide:text-right"
    : "flex gap-sm wide:block wide:flex-3";

const isChange = (value: string | null | Change): value is Change =>
  value !== null && typeof value === "object";

// What a cell draws: its value, or a change's before and after values.
function parts(value: string | null | Change): { text: string | null; after: boolean }[] {
  return isChange(value)
    ? [
        { text: value.before, after: false },
        { text: value.after, after: true },
      ]
    : [{ text: value, after: false }];
}

const valueClasses = (after: boolean) => (after ? "font-bold" : "");

const headerCellClasses = (numeric: boolean | undefined) =>
  numeric === true ? "wide:flex-1 wide:text-right" : "wide:flex-3";
</script>

<template>
  <div
    role="table"
    :aria-label="label"
    :aria-rowcount="rows.length + 1"
    class="rounded-md border border-border bg-surface-raised text-md shadow-raised"
  >
    <div role="rowgroup" :class="headerGroupClasses">
      <div role="row" aria-rowindex="1" :class="headerRowClasses">
        <div
          v-for="column in columns"
          :key="column.label"
          role="columnheader"
          class="text-sm font-bold text-text-muted"
          :class="headerCellClasses(column.numeric)"
        >
          {{ column.label }}
        </div>
      </div>
    </div>
    <div
      ref="body"
      role="rowgroup"
      class="relative"
      :style="short ? undefined : { height: `${String(virtualizer.getTotalSize())}px` }"
    >
      <div
        v-for="{ index, start, row, key } in drawnRows"
        :key="key"
        :ref="measure"
        role="row"
        :aria-rowindex="index + 2"
        :data-index="index"
        :class="rowClasses(short)"
        :style="short ? undefined : { transform: `translateY(${String(start - scrollMargin)}px)` }"
      >
        <div
          v-for="column in columns"
          :key="column.label"
          role="cell"
          :class="cellClasses(column.numeric)"
        >
          <span aria-hidden="true" class="shrink-0 text-sm text-text-muted wide:hidden">
            {{ column.label }}
          </span>
          <input
            v-if="column.edit !== undefined"
            type="text"
            :class="inputClasses"
            :value="column.edit.text(row)"
            :aria-label="column.edit.name(row)"
            :inputmode="column.numeric ? 'numeric' : undefined"
            :disabled="disabled"
            @input="typed(column.edit, row, $event)"
          />
          <span v-else class="wrap-anywhere">
            <template v-for="(part, place) in parts(column.value(row))" :key="place">
              <template v-if="place > 0">{{ " → " }}</template>
              <span v-if="part.text === null" class="text-text-muted">
                <span aria-hidden="true">—</span><span class="sr-only">none</span>
              </span>
              <span v-else :class="valueClasses(part.after)">{{ part.text }}</span>
            </template>
            <template v-if="isChange(column.value(row))">
              {{ " " }}<span class="text-sm font-bold text-accent">changed</span>
            </template>
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
