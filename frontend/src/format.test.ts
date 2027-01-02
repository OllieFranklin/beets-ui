import * as fc from "fast-check";
import { describe, expect, it } from "vitest";

import { formatChosen, formatLength } from "./format";

describe("what an import was started with", () => {
  it.each([
    [["Various/One"], "Various/One"],
    [["."], "Inbox"],
    [["Various/One", "Various/Two"], "2 albums"],
  ])("of %j is written %s", (chosen, written) => {
    expect(formatChosen(chosen)).toBe(written);
  });
});

describe("a track's length", () => {
  it.each([
    [0, "0:00"],
    [5, "0:05"],
    [59, "0:59"],
    [60, "1:00"],
    [284, "4:44"],
    [3599, "59:59"],
    [3600, "1:00:00"],
    [3661, "1:01:01"],
    [36000, "10:00:00"],
    [283.6, "4:44"],
  ])("of %s seconds is written %s", (seconds, written) => {
    expect(formatLength(seconds)).toBe(written);
  });

  it("reads back as the same whole number of seconds", async () => {
    await fc.assert(
      fc.property(fc.integer({ min: 0, max: 1_000_000 }), (seconds) => {
        const parts = formatLength(seconds).split(":").map(Number);
        const total = parts.reduce((sum, part) => sum * 60 + part, 0);

        expect(total).toBe(seconds);
        expect(parts.slice(1).every((part) => part < 60)).toBe(true);
      }),
    );
  });
});
