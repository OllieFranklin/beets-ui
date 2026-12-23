/** A column of the kit's Table. */
export type Column<Row> = {
  /** The column's header. */
  label: string;
  /** The cell's text for a row; null when it has no value. */
  value: (row: Row) => string | null;
  /** Numbers: right-aligned and narrower on a wide screen. */
  numeric?: boolean;
  /** Whether the cell's value is a change, such as a tag an import would change: it is marked. */
  changed?: (row: Row) => boolean;
};
