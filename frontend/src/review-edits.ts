import type { EditableTag, TagValue } from "./queries/imports";

// The edits typed in an album's review, as text, and the values they stand for.

/** The text typed for each tag edited, by tag name. */
export type Drafts = ReadonlyMap<string, string>;

/** What a typed text stands for: a value, null to clear the tag, or why it is neither. */
export type Typed = { value: TagValue | null } | { problem: string };

const NUMBER = /^[+-]?\d+(\.\d+)?$/;
const WHOLE_NUMBER = /^\d+$/;

function numberOf(tag: EditableTag, text: string): Typed {
  const whole = tag.kind === "whole_number";
  const value = (whole ? WHOLE_NUMBER : NUMBER).test(text) ? Number(text) : undefined;
  const { minimum, maximum } = tag;
  if (
    value === undefined ||
    (minimum !== null && value < minimum) ||
    (maximum !== null && value > maximum)
  ) {
    const range =
      minimum === null || maximum === null ? "" : ` from ${String(minimum)} to ${String(maximum)}`;
    return { problem: `must be a ${whole ? "whole number" : "number"}${range}, or empty` };
  }
  return { value };
}

/** Reads `text`, typed for `tag`, as `formatTagValue` writes its values. */
export function readTyped(tag: EditableTag, text: string): Typed {
  const trimmed = text.trim();
  if (trimmed === "") {
    return tag.required ? { problem: "can't be empty" } : { value: null };
  }
  switch (tag.kind) {
    case "text":
      return { value: trimmed };
    case "list": {
      const values = trimmed
        .split("; ")
        .map((value) => value.trim())
        .filter((value) => value !== "");
      return { value: values };
    }
    case "yes_no": {
      const answer = trimmed.toLowerCase();
      return answer === "yes" || answer === "no"
        ? { value: answer === "yes" }
        : { problem: "must be yes or no, or empty" };
    }
    case "whole_number":
    case "decimal":
      return numberOf(tag, trimmed);
  }
}

/** What is wrong with each draft that stands for no value, such as "year must be…". */
export function problemsIn(drafts: Drafts, editable: readonly EditableTag[]): string[] {
  return editable.flatMap((tag) => {
    const text = drafts.get(tag.tag);
    const typed = text === undefined ? undefined : readTyped(tag, text);
    return typed !== undefined && "problem" in typed ? [`${tag.tag} ${typed.problem}.`] : [];
  });
}

/** The edits `drafts` stand for, as a `keep` answer sends them. */
export function editsFrom(
  drafts: Drafts,
  editable: readonly EditableTag[],
): Record<string, TagValue | null> {
  const edits: Record<string, TagValue | null> = {};
  for (const tag of editable) {
    const text = drafts.get(tag.tag);
    const typed = text === undefined ? undefined : readTyped(tag, text);
    if (typed !== undefined && "value" in typed) {
      edits[tag.tag] = typed.value;
    }
  }
  return edits;
}
