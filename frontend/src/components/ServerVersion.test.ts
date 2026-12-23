import { enableAutoUnmount, flushPromises } from "@vue/test-utils";
import fc from "fast-check";
import { afterEach, describe, expect, it } from "vitest";

import { failToConnect, json, mountWithQueries, neverRespond, respondWith } from "../testing";
import ServerVersion from "./ServerVersion.vue";

enableAutoUnmount(afterEach);

describe("the server's version", () => {
  it("says it is connecting until the server responds", () => {
    neverRespond();

    const wrapper = mountWithQueries(ServerVersion);

    expect(wrapper.get("[role=status]").text()).toContain("Connecting");
  });

  it("shows the version once loaded", async () => {
    respondWith(json({ status: "ok", version: "1.2.3" }));

    const wrapper = mountWithQueries(ServerVersion);
    await flushPromises();

    expect(wrapper.get("[data-testid=version]").text()).toBe("1.2.3");
  });

  it("says when the server can't be reached, without an alert", async () => {
    failToConnect();

    const wrapper = mountWithQueries(ServerVersion);
    await flushPromises();

    expect(wrapper.text()).toContain("Server version unknown");
    expect(wrapper.text()).toContain("Couldn't reach the server");
    expect(wrapper.find("[role=alert]").exists()).toBe(false);
  });

  it("renders any server-supplied version verbatim as text, never as markup", async () => {
    await fc.assert(
      fc.asyncProperty(fc.string(), async (version) => {
        respondWith(json({ status: "ok", version }));

        const wrapper = mountWithQueries(ServerVersion);
        await flushPromises();
        const element = wrapper.get("[data-testid=version]").element;
        wrapper.unmount();

        expect(element.textContent).toBe(version);
        expect(element.children).toHaveLength(0);
      }),
    );
  });
});
