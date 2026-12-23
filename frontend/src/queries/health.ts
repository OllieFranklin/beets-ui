import { useQuery } from "@tanstack/vue-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { responseError, send } from "./errors";

export type Health = components["schemas"]["Health"];

const healthKey = ["health"] as const;

/** The server's status and version. */
export function useHealth() {
  return useQuery({
    queryKey: healthKey,
    queryFn: async ({ signal }): Promise<Health> => {
      const { data, error, response } = await send(() => api.GET("/api/health", { signal }));
      if (data === undefined) {
        throw responseError(response.status, error);
      }
      return data;
    },
  });
}
