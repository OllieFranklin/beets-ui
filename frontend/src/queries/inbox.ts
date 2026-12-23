import { useQuery } from "@tanstack/vue-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { responseError, send } from "./errors";

export type Inbox = components["schemas"]["Inbox"];
export type InboxAlbum = components["schemas"]["InboxAlbum"];
export type InboxFolder = components["schemas"]["InboxFolder"];
export type LeftOutFile = components["schemas"]["LeftOutFile"];
export type NotImportableReason = NonNullable<InboxFolder["not_importable"]>;

const inboxKey = ["inbox"] as const;

/**
 * The inbox as an import of all of it would find it (`GET /api/inbox`): its
 * albums in import order, and its folders as a tree. Listing opens every
 * file, so it isn't refetched until the page loads again.
 */
export function useInbox() {
  return useQuery({
    queryKey: inboxKey,
    queryFn: async ({ signal }): Promise<Inbox> => {
      const { data, error, response } = await send(() => api.GET("/api/inbox", { signal }));
      if (data === undefined) {
        throw responseError(response.status, error);
      }
      return data;
    },
  });
}
