import { useMutation, useQueryClient } from "@tanstack/vue-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { responseError, send } from "./errors";
import { refetchTracks } from "./tracks";

export type LibraryCreated = components["schemas"]["LibraryCreated"];

/**
 * Creates an empty library, on a new install (`POST /api/library`). Then loads
 * the tracks again, and stays pending until they have loaded, so the page
 * doesn't offer to create the library again in between.
 */
export function useCreateLibrary() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (): Promise<LibraryCreated> => {
      const { data, error, response } = await send(() => api.POST("/api/library", { body: {} }));
      if (data === undefined) {
        throw responseError(response.status, error);
      }
      return data;
    },
    onSuccess: () => refetchTracks(queryClient),
  });
}
