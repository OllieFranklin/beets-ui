/** A column of the kit's Table. */
export type Column<Row> = {
  /** The column's header. */
  label: string;
  /** The cell's text for a row; null when it has no value. */
  value: (row: Row) => string | null;
  /** Numbers: right-aligned and narrower on a wide screen. */
  numeric?: boolean;
};
