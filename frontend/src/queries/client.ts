import { QueryClient } from "@tanstack/vue-query";

/**
 * The app's query client. Failed requests aren't retried: the API's errors
 * (a missing library, an unreadable row) don't go away by asking again, and
 * a retry would only delay the message.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}
