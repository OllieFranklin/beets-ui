import { type QueryClient, useQuery } from "@tanstack/vue-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { responseError, send } from "./errors";

export type Track = components["schemas"]["Track"];

const tracksKey = ["tracks"] as const;

/** Every track in the library, in the API's order (by id). */
export function useTracks() {
  return useQuery({
    queryKey: tracksKey,
    queryFn: async ({ signal }): Promise<Track[]> => {
      const { data, error, response } = await send(() => api.GET("/api/tracks", { signal }));
      if (data === undefined) {
        throw responseError(response.status, error);
      }
      return data;
    },
  });
}

/**
 * Loads the tracks again, for a change that affects them. Resolves once they
 * have loaded, or failed to.
 */
export function refetchTracks(queryClient: QueryClient): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: tracksKey });
}
