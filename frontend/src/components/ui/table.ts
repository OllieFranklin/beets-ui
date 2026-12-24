/** A value a cell shows as a change, such as a tag an import would change. */
export type Change = { before: string | null; after: string | null };

/** A cell to type into, in a short Table. */
export type CellEdit<Row> = {
  /** The text in the cell. */
  text: (row: Row) => string;
  /** Called with the cell's new text as it is typed. */
  input: (row: Row, text: string) => void;
  /** The cell's accessible name, such as "Title of 01 Intro.flac". */
  name: (row: Row) => string;
};

/** A column of the kit's Table: of text to read, or, in a short table, of cells to type into. */
export type Column<Row> = {
  /** The column's header. */
  label: string;
  /** Numbers: right-aligned and narrower on a wide screen, and typed on a keypad of digits. */
  numeric?: boolean;
} & (
  | {
      /** The cell's text for a row; null when it has no value, or a change from one value to another. */
      value: (row: Row) => string | null | Change;
      edit?: never;
    }
  | { edit: CellEdit<Row>; value?: never }
);
