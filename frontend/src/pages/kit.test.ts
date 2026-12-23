import { mount } from "@vue/test-utils";
import type { Component } from "vue";
import { beforeEach, expect, it, vi } from "vitest";

import { routerAt } from "../testing";
import KitPage from "./kit.vue";

// Every file in components/ui/, so a new kit component is checked too.
const kit = import.meta.glob<Component>("../components/ui/*.vue", {
  eager: true,
  import: "default",
});

// The Table's virtualizer scrolls the window to where it already is when it
// starts. jsdom doesn't implement scrolling, and says so on the console.
beforeEach(() => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
});

it("shows every kit component", async () => {
  const page = mount(KitPage, { global: { plugins: [await routerAt("/kit")] } });

  const missing = Object.entries(kit)
    .filter(([, component]) => !page.findComponent(component).exists())
    .map(([path]) => path);

  expect(Object.keys(kit).length).toBeGreaterThan(0);
  expect(missing, "components missing from the kit page").toEqual([]);
});
