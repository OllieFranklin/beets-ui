// @vitest-environment node
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { createRoutesContext, resolveOptions } from "vue-router/unplugin";
import { expect, it } from "vitest";

const frontend = resolve(import.meta.dirname, "..");

// typed-router.d.ts is written by the router's Vite plugin whenever Vite runs,
// but the type check doesn't run Vite. This regenerates it the way the plugin
// in vite.config.ts does, and fails if the committed copy is stale.
it("the committed route types match the pages in src/pages/", async () => {
  const directory = await mkdtemp(join(tmpdir(), "typed-router-"));
  try {
    const generated = join(directory, "typed-router.d.ts");
    const context = createRoutesContext(
      resolveOptions({ root: frontend, dts: generated, watch: false, caseSensitive: true }),
    );
    await context.scanPages(false);

    const committed = await readFile(join(frontend, "src", "typed-router.d.ts"), "utf8");
    expect(committed.replaceAll("\r\n", "\n"), "run `pnpm --dir frontend exec vite build`").toBe(
      await readFile(generated, "utf8"),
    );
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
