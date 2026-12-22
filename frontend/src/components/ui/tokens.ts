// The token names a kit component's props accept. Each list matches a group of
// tokens in theme.css; the kit page shows every entry.

export const spaces = ["xs", "sm", "md", "lg", "xl"] as const;
export type Space = (typeof spaces)[number];

export const colors = [
  "surface",
  "surface-raised",
  "text",
  "text-muted",
  "border",
  "accent",
  "danger",
  "warning",
  "success",
] as const;
export type Color = (typeof colors)[number];

export const textSizes = ["sm", "md", "lg"] as const;
export type TextSize = (typeof textSizes)[number];

export const weights = ["regular", "bold"] as const;
export type Weight = (typeof weights)[number];

export const radii = ["sm", "md"] as const;
export type Radius = (typeof radii)[number];
