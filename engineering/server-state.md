# Server state

How the frontend loads data from the API and shows its errors: the query
composables, the rule that keeps API calls in them, and the error messages.
How pages are built from the kit is in [frontend.md](frontend.md).

Everything that comes from the API goes through TanStack Query
(`@tanstack/vue-query`). It keeps each response, knows when it is loading or
has failed, and shares one request between the components that need it.

- **One composable per endpoint,** in `src/queries/`: `useTracks()` for
  `GET /api/tracks`, `useHealth()` for `GET /api/health`, `useInbox()` for
  `GET /api/inbox`. Each owns its query
  key, which nothing outside its file uses, and its polling interval, if it
  polls, and returns `useQuery`'s result.
- **One mutation per endpoint that changes something,** also in
  `src/queries/`: `useCreateLibrary()` for `POST /api/library`,
  `useStartImport()` for `POST /api/import`. It returns
  `useMutation`'s result, and refetches what the change affects through a
  function the query's own file exports (`refetchTracks`), so the key stays
  private to that file. Its `onSuccess` returns that refetch, so the
  mutation stays pending until the new data has loaded: the page never shows
  the old state with the action done. A mutation that changes nothing
  loaded refetches nothing: starting an import changes the library only
  once an album is saved.
- **Nothing else calls the API.** Outside `src/queries/` and `src/api/` (the
  client itself), lint reports an import of the API client or of
  `openapi-fetch` (`no-restricted-imports`), and any use of `fetch`
  (`no-restricted-globals`, and `no-restricted-properties` for
  `globalThis.fetch`, `window.fetch` and `self.fetch`). Tested in
  `kit-rules.test.ts`.
- **No retries.** `queries/client.ts` creates the client with `retry: false`.
  The API's errors, such as a missing library, don't go away by asking again,
  and three retries would only delay the message by seconds.
- **No refetch on focus.** The client also sets `refetchOnWindowFocus: false`.
  The library can be thousands of tracks, and changes only through beets-ui,
  whose mutations refetch what they affect. A query that must stay current,
  such as the import's status, polls instead (`refetchInterval`).
- **A component reads one state at a time.** A page turns the query's error
  and data into one `computed` union (loading, failed or loaded) and the
  template switches on it, so the type check sees that loaded data is there.
- **Loaded data stays.** When a refetch fails, TanStack Query keeps the data
  and sets the error. A page shows the data, with the failure above it in a
  `warning` `Alert`, rather than replacing it with the error: the owner keeps
  the list and their place in it. Only a query that never loaded shows its
  failure alone, in a `danger` `Alert`.

## Errors

`queries/errors.ts` turns every failed request into the message the owner
sees, so the same failure reads the same way on every screen.

- A query throws an `ApiError`, which says why the request failed:
  - `network`: no response at all. Only the client's `fetch` reports this, by
    throwing `FetchFailedError` (`api/client.ts`), so a response that did
    arrive is never mistaken for a missing server;
  - `unreadable`: a success whose body isn't JSON or is empty, such as a
    proxy's login page in place of the API. openapi-fetch parses a
    successful body itself and throws if it can't;
  - `http`: a failure with no error body the API documents, such as a
    proxy's 502;
  - `api`: a documented error. The body is checked against the documented
    shapes, not trusted.
- `errorMessage(error)` gives the message. It switches over the documented
  error codes, so a code the backend adds fails the type check and
  `switch-exhaustiveness-check` until it has a message. A list of the
  `LibraryUnavailable` codes, checked with `satisfies`, fails the same way.
- Each message says what is wrong and, where the owner can act, what to do.
  Where the server's message adds details the owner needs, such as which
  columns differ or a backup's file name, it follows as "Details: …". The
  server's messages never include a host path ([beets.md](beets.md#api-errors)),
  and the frontend's own name only container paths such as `/config`.
- A page shows a failed query's message in an `Alert` with tone `danger`.
  A failed mutation's message goes the same way, beside the control that
  sent it.
- **An error with an action.** Where the owner can fix an error from the
  page, the page tells its code apart with `errorCode(error)` and shows
  the action in place of the message. Only `library_not_found` has one:
  the library page explains that no library was found and offers to
  create one (`useCreateLibrary`). Every other error shows its message,
  with no action.

Component tests stub `fetch`, the boundary the API client calls, using the
helpers in `testing.ts`, and give each mount its own query client.
