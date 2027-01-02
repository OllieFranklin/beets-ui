import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { responseError, send } from "./errors";

export type ImportStatus = components["schemas"]["ImportStatus"];
export type ImportRunning = components["schemas"]["ImportRunning"];
export type AlbumQuestion = components["schemas"]["AlbumQuestion"];
export type Candidate = components["schemas"]["Candidate"];
export type ExistingAlbum = components["schemas"]["ExistingAlbum"];
export type AlbumName = components["schemas"]["AlbumName"];
export type DuplicateChoice = NonNullable<components["schemas"]["AsIsAnswer"]["duplicate_action"]>;
export type KeptCandidates = NonNullable<AlbumQuestion["kept"]>;
export type MatchDetail = components["schemas"]["MatchDetail"];
export type Penalty = components["schemas"]["Penalty"];
export type AlbumTagChange = components["schemas"]["AlbumTagChange"];
export type FileChange = components["schemas"]["FileChange"];
export type ReleaseTrack = components["schemas"]["ReleaseTrack"];
export type AlbumResult = components["schemas"]["AlbumResult"];
export type LeftFile = components["schemas"]["LeftFile"];
export type InterruptedAlbum = components["schemas"]["InterruptedAlbum"];
export type EditOwnTagsAnswer = components["schemas"]["EditOwnTagsAnswer"];
export type AlbumTagEdits = components["schemas"]["AlbumTagEdits"];
export type TrackTagEdits = components["schemas"]["TrackTagEdits"];
export type AlbumReview = components["schemas"]["AlbumReview"];
export type ReviewedTrack = components["schemas"]["ReviewedTrack"];
export type TagComparison = components["schemas"]["TagComparison"];
export type TagValue = components["schemas"]["TagValue"];
export type EditableTag = components["schemas"]["EditableTag"];
export type KeepAnswer = components["schemas"]["KeepAnswer"];
export type Answer =
  | components["schemas"]["ApplyAnswer"]
  | components["schemas"]["AsIsAnswer"]
  | EditOwnTagsAnswer
  | components["schemas"]["SkipAnswer"]
  | components["schemas"]["StopAnswer"]
  | components["schemas"]["SearchAnswer"]
  | components["schemas"]["ReleaseIdAnswer"]
  | components["schemas"]["RescanAnswer"]
  | KeepAnswer
  | components["schemas"]["RemoveAnswer"];

const importKey = ["import"] as const;

/** How often the status is fetched while the import is running. */
export const RUNNING_POLL_INTERVAL = 1000;

/**
 * The current or last import (`GET /api/import`), or null if none has run
 * since the server started. While it is running, looking an album up or
 * saving one, it is fetched again every second. Once it waits for an answer,
 * or for an album's review, or has ended, it changes only when it is answered or another import starts,
 * which refetch it.
 */
export function useImport() {
  return useQuery({
    queryKey: importKey,
    queryFn: async ({ signal }): Promise<ImportStatus | null> => {
      const { data, error, response } = await send(() => api.GET("/api/import", { signal }));
      if (data === undefined) {
        throw responseError(response.status, error);
      }
      return data;
    },
    refetchInterval: (query) =>
      query.state.data?.status === "running" ? RUNNING_POLL_INTERVAL : false,
  });
}

/** Loads the import's status again, for a change that affects it. */
function refetchImport(queryClient: QueryClient): Promise<void> {
  return queryClient.refetchQueries({ queryKey: importKey });
}

/**
 * Starts importing albums of the inbox (`POST /api/import`), each named by
 * the folder it starts in, which then runs on the server. Then loads the import's status again, and stays
 * pending until it has loaded, so a page never shows the last import as
 * current. The library changes only once an album is saved, and the library
 * page loads it again when it is shown.
 */
export function useStartImport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (albums: string[]): Promise<ImportRunning> => {
      const { data, error, response } = await send(() =>
        api.POST("/api/import", { body: { albums } }),
      );
      if (data === undefined) {
        throw responseError(response.status, error);
      }
      return data;
    },
    onSuccess: () => refetchImport(queryClient),
  });
}

/**
 * Answers the album the import waits on (`POST /api/import/answer`). Then
 * loads the import's status again, whether or not the answer was accepted: a
 * refused answer means the import moved on, such as when another tab
 * answered first. It stays pending until the status has loaded.
 */
export function useAnswerImport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (answer: Answer): Promise<ImportRunning> => {
      const { data, error, response } = await send(() =>
        api.POST("/api/import/answer", { body: answer }),
      );
      if (data === undefined) {
        throw responseError(response.status, error);
      }
      return data;
    },
    onSettled: () => refetchImport(queryClient),
  });
}
