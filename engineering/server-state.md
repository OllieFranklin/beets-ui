# Server state

How the frontend loads data from the API and shows its errors: the query
composables, the rule that keeps API calls in them, and the error messages.
How pages are built from the kit is in [frontend.md](frontend.md).

Everything that comes from the API goes through TanStack Query
(`@tanstack/vue-query`). It keeps each response, knows when it is loading or
has failed, and shares one request between the components that need it.

Lint keeps API calls in `src/queries/` (below). How code there and in pages
uses them is convention, checked in review:

- **One composable per endpoint,** in `src/queries/`, named after it, such
  as `useTracks()` for `GET /api/tracks`. Each owns its query key, which
  nothing outside its file uses, and its polling interval if it polls, and
  returns `useQuery`'s result.
- **One mutation per endpoint that changes something,** also in
  `src/queries/`, such as `useCreateLibrary()` for `POST /api/library`. It
  returns
  `useMutation`'s result, and refetches what the change affects through a
  function in the query's own file (`refetchTracks`, `refetchImport`),
  exported only when the mutation is in another file, so the key stays
  private to that file. Its `onSuccess` returns that refetch, so the
  mutation stays pending until the new data has loaded: the page never shows
  the old state with the action done. Starting an import refetches the
  import's status, not the library, which changes only once an album is
  saved; the library page loads the tracks again whenever it is shown.
- **A refused answer refetches too.** `useAnswerImport()` refetches in
  `onSettled`, not `onSuccess`: a refusal means the import has moved on,
  such as when another tab answered first, so the page shows it as it is
  now, with the refusal's message above it.
- **Nothing else calls the API,** which is enforced. Outside `src/queries/` and `src/api/` (the
  client itself), lint reports an import of the API client or of
  `openapi-fetch` (`no-restricted-imports`), and any use of `fetch`
  (`no-restricted-globals`, and `no-restricted-properties` for
  `globalThis.fetch`, `window.fetch` and `self.fetch`). Tested in
  `kit-rules.test.ts`.
- **No retries, and no refetch on focus.** `queries/client.ts` sets both,
  and says why.
- **Polling only while something changes.** `useImport()` polls once a
  second while the import is `running`, and not at all once it waits or has
  ended, when only an answer or a new import changes it, and those refetch
  it. Every page that uses the query shares the one poll.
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
  `switch-exhaustiveness-check` until it has a message. The list of the
  codes whose body holds only a message, which `documentedBody` checks a
  response against, fails the same way (`satisfies`).
- Each message says what is wrong and, where the owner can act, what to do.
  Where the server's message adds details the owner needs, such as which
  columns differ or a backup's file name, it follows as "Details: …". The
  server's messages never include a host path ([beets.md](beets.md#api-errors)),
  and the frontend's own name only container paths such as `/config`.
- A page shows a failed query's message in an `Alert` with tone `danger`,
  and a failed mutation's beside the control that sent it: a convention,
  checked in review. The server's version in the header is the exception:
  it shows the message in its own muted text, so the page below carries on.
- **An error with an action.** Where the owner can fix an error from the
  page, the page tells its code apart with `errorCode(error)` and shows
  the action in place of the message. Only `library_not_found` has one:
  the library page explains that no library was found and offers to
  create one (`useCreateLibrary`). Every other error shows its message,
  with no action.

Component tests stub `fetch`, the boundary the API client calls, using the
helpers in `testing.ts`, and give each mount its own query client.
