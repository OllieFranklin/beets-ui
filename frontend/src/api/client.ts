import createClient from "openapi-fetch";

import type { paths } from "./schema";

// Typed against the generated OpenAPI contract (see `just gen-api`).
// `fetch` is resolved per request so tests can stub the network boundary.
export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (request) => globalThis.fetch(request),
});
