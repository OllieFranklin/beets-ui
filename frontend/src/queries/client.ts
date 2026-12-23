import { QueryClient } from "@tanstack/vue-query";

/**
 * The app's query client.
 *
 * - Failed requests aren't retried: the API's errors (a missing library, an
 *   unreadable row) don't go away by asking again, and a retry would only
 *   delay the message.
 * - Data isn't refetched when the window regains focus. The library can be
 *   thousands of tracks, and it changes only through beets-ui, whose changes
 *   refetch what they affect. A composable that must stay current, such as
 *   the import's status, polls instead.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  });
}
