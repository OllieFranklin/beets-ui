import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, expect, it } from "vitest";

import { routerAt } from "../../testing";
import Link from "./Link.vue";

enableAutoUnmount(afterEach);

const Links = {
  components: { Link },
  template: `<nav><Link to="/">Library</Link><Link to="/inbox">Inbox</Link></nav>`,
};

it("marks the link to the page being shown as the current page", async () => {
  const wrapper = mount(Links, { global: { plugins: [await routerAt("/inbox")] } });

  const [library, inbox] = wrapper.findAll("a");
  expect(library?.attributes()).toMatchObject({ href: "/" });
  expect(library?.attributes("aria-current")).toBeUndefined();
  expect(inbox?.attributes()).toMatchObject({ href: "/inbox", "aria-current": "page" });
});

it("goes to its page when clicked", async () => {
  const router = await routerAt("/");
  const wrapper = mount(Links, { global: { plugins: [router] } });

  await wrapper.findAll("a")[1]?.trigger("click");
  await flushPromises();

  expect(router.currentRoute.value.path).toBe("/inbox");
});
