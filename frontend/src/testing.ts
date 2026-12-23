import { VueQueryPlugin } from "@tanstack/vue-query";
import { mount } from "@vue/test-utils";
import type { Component } from "vue";
import { vi } from "vitest";

import { createQueryClient } from "./queries/client";

// Helpers for component tests that load data through src/queries/. Tests stub
// the network at `fetch`, the boundary the API client calls.

/** Mounts a component with its own query client, so no test sees another's data. */
export function mountWithQueries(component: Component) {
  return mount(component, {
    global: { plugins: [[VueQueryPlugin, { queryClient: createQueryClient() }]] },
  });
}

/** Answers every request with this response, built afresh for each request. */
export function respondWith(response: () => Response): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(response())),
  );
}

/** A JSON response. */
export function json(body: unknown, status = 200): () => Response {
  return () =>
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
}

/** Never answers, so the page stays loading. */
export function neverRespond(): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise<never>(() => undefined)),
  );
}

/** Fails every request without a response, as when the server is down. */
export function failToConnect(): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))),
  );
}
