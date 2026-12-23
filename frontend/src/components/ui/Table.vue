<script setup lang="ts" generic="Row">
import { useWindowVirtualizer } from "@tanstack/vue-virtual";
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef } from "vue";

import type { Column } from "./table";

// A table of text, for any number of rows. Only the rows near the visible
// ones are in the DOM: the page scrolls as usual, and rows are placed as it
// does. So it is built from ARIA roles, not <table>, and tells assistive
// technology the full row count and each row's place in it.
//
// Wide screens show columns. Narrow screens show each row as a block, one
// cell per line, labelled with its column. A cell with no value (null) is
// shown the same way everywhere: a muted dash, read as "none".
//
// The only style bindings in the kit are here: the virtualizer's computed
// pixel positions, which no token expresses. See engineering/kit-rules.md#limits.

const { label, columns, rows, rowKey } = defineProps<{
  /** The table's accessible name. */
  label: string;
  columns: readonly Column<Row>[];
  rows: readonly Row[];
  /** A value unique to each row, for keeping rows apart as the list changes. */
  rowKey: (row: Row) => string | number;
}>();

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
    count: rows.length,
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
  virtualizer.value.getVirtualItems().flatMap((item) => {
    const row = rows[item.index];
    return row === undefined ? [] : [{ item, row, key: rowKey(row) }];
  }),
);

function measure(element: unknown): void {
  if (element instanceof Element) {
    virtualizer.value.measureElement(element);
  }
}

const rowClasses =
  "absolute flex w-full flex-col gap-xs border-b border-border px-md py-sm wide:flex-row wide:gap-md wide:py-xs";

// On a narrow screen the headers are hidden from view but stay in the
// accessibility tree. `not-sr-only` also resets padding, so it goes on the
// row group and the padding on the row.
const headerGroupClasses = "sr-only wide:not-sr-only";

const headerRowClasses = "flex gap-md border-b border-border px-md py-xs";

const cellClasses = (numeric: boolean | undefined) =>
  numeric === true
    ? "flex gap-sm wide:block wide:flex-1 wide:text-right"
    : "flex gap-sm wide:block wide:flex-3";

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
      :style="{ height: `${String(virtualizer.getTotalSize())}px` }"
    >
      <div
        v-for="{ item, row, key } in drawnRows"
        :key="key"
        :ref="measure"
        role="row"
        :aria-rowindex="item.index + 2"
        :data-index="item.index"
        :class="rowClasses"
        :style="{ transform: `translateY(${String(item.start - scrollMargin)}px)` }"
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
          <span v-if="column.value(row) === null" class="text-text-muted">
            <span aria-hidden="true">—</span><span class="sr-only">none</span>
          </span>
          <span v-else class="wrap-anywhere">{{ column.value(row) }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
