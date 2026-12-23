import createClient from "openapi-fetch";

import type { paths } from "./schema";

/**
 * The request got no response at all: the server is down or unreachable.
 * Thrown only by `fetch` itself, so an error while reading a response that
 * did arrive is never mistaken for it.
 */
export class FetchFailedError extends Error {
  constructor(options: ErrorOptions) {
    super("The request got no response", options);
    this.name = "FetchFailedError";
  }
}

// Typed against the generated OpenAPI contract (see `just gen-api`).
// `fetch` is resolved per request so tests can stub the network boundary.
export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: async (request) => {
    try {
      return await globalThis.fetch(request);
    } catch (cause: unknown) {
      throw new FetchFailedError({ cause });
    }
  },
});
