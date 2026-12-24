/** A value a cell shows as a change, such as a tag an import would change. */
export type Change = { before: string | null; after: string | null };

/** A column of the kit's Table. */
export type Column<Row> = {
  /** The column's header. */
  label: string;
  /** The cell's text for a row; null when it has no value, or a change from one value to another. */
  value: (row: Row) => string | null | Change;
  /** Numbers: right-aligned and narrower on a wide screen. */
  numeric?: boolean;
};
