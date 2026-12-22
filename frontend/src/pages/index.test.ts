import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import fc from "fast-check";
import { afterEach, describe, expect, it, vi } from "vitest";

import HealthPage from "./index.vue";

enableAutoUnmount(afterEach);

function respondWith(body: unknown, status = 200): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify(body), {
          status,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    ),
  );
}

describe("the health page", () => {
  it("shows a loading state until the server responds", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<never>(() => undefined)),
    );

    const wrapper = mount(HealthPage);

    expect(wrapper.get("[role=status]").text()).toContain("Connecting");
  });

  it("displays the server version once loaded", async () => {
    respondWith({ status: "ok", version: "1.2.3" });

    const wrapper = mount(HealthPage);
    await flushPromises();

    expect(wrapper.get("[data-testid=version]").text()).toBe("1.2.3");
    expect(wrapper.find("[role=alert]").exists()).toBe(false);
  });

  it("reports an HTTP error from the server", async () => {
    respondWith({ detail: "boom" }, 500);

    const wrapper = mount(HealthPage);
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toContain("HTTP 500");
  });

  it("reports a network failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))),
    );

    const wrapper = mount(HealthPage);
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toContain("Failed to fetch");
  });

  it("renders any server-supplied version verbatim as text, never as markup", async () => {
    await fc.assert(
      fc.asyncProperty(fc.string(), async (version) => {
        respondWith({ status: "ok", version });

        const wrapper = mount(HealthPage);
        await flushPromises();
        const element = wrapper.get("[data-testid=version]").element;
        wrapper.unmount();

        expect(element.textContent).toBe(version);
        expect(element.children).toHaveLength(0);
      }),
    );
  });
});
