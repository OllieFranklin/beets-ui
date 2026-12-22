// The e2e apps have no outside network (compose.yaml), so an album's
// MusicBrainz lookup fails, but only after Beets' retries, about 30 s. Only
// then does the album wait for an answer.

// How long to wait for an album's question to appear.
export const OFFLINE_LOOKUP_TIMEOUT = 90_000;

// The whole test, for one import that includes such a lookup.
export const OFFLINE_IMPORT_TEST_TIMEOUT = 120_000;
