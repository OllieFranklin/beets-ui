# Backend layout

Where each kind of backend code lives, when to split a module, and the limits
that check it. Read this before adding code to a module in `backend/src`, or
a test file in `backend/tests`. What the library adapter may do with Beets is
in [beets.md](beets.md), and the import's design in
[importing.md](importing.md).

## Module layout

Paths are relative to `backend/src/beets_ui/`.

| Code                                                                                  | Lives in                                                                |
| ------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| The ASGI entry point, configured from the environment                                 | `main.py`                                                               |
| Building the app: lifespan, routers, exception handlers, the frontend                 | `app.py`                                                                |
| What runs at startup, before the first request: migration and cleanup                 | `startup.py`                                                            |
| Where the data areas are, from their variables                                        | `locations.py`                                                          |
| Whether a data area can be used, raised as `AreaUnavailableError`                     | `areas.py`                                                              |
| Exporting and checking `openapi.json`                                                 | `openapi.py`                                                            |
| Every request and response body in `openapi.json`, one module per area of the API     | `models/health.py`, `tracks.py`, `imports.py`, `inbox.py`, `library.py` |
| What a client sends to `/api/import`: the albums, and the answers                     | `models/import_requests.py`                                             |
| What became of each album an import finished                                          | `models/import_results.py`                                              |
| The review of an album just saved: every tag before and now                           | `models/review.py`                                                      |
| Files an import leaves out, and an album's folders in the inbox                       | `models/left_out.py`                                                    |
| A release offered in an album's question, and how it was found                        | `models/candidates.py`                                                  |
| What each option in an album's question would change                                  | `models/match_detail.py`                                                |
| Albums an import would duplicate, and what became of them                             | `models/duplicates.py`                                                  |
| An album an import left half-imported, and its cleanup                                | `models/interrupted.py`                                                 |
| Every error body, and the error codes each can carry                                  | `models/errors.py`                                                      |
| The strict base of the API's models                                                   | `models/base.py`                                                        |
| Routes, one `APIRouter` per area of the API                                           | `api/health.py`, `tracks.py`, `imports.py`, `inbox.py`, `library.py`    |
| What the routes share (data areas, importer, startup outcome)                         | `api/context.py`                                                        |
| Each error code's status, routes' error responses, and the handlers                   | `api/errors.py`                                                         |
| Serving the built frontend                                                            | `api/frontend.py`                                                       |
| Everything that touches Beets: the library adapter, and its interface                 | `library/`, `library/__init__.py`                                       |
| The adapter's errors about the library (reading or migrating it)                      | `library/errors.py`                                                     |
| The errors of creating a library: a failure, or a refusal                             | `library/creation_errors.py`                                            |
| The import's refusals                                                                 | `library/import_errors.py`                                              |
| Reading tracks                                                                        | `library/reader.py`                                                     |
| Migration, its backups, and the schema comparison                                     | `library/migration.py`, `backup.py`, `schema.py`                        |
| Creating a library on a new install                                                   | `library/creation.py`                                                   |
| Starting an import, one at a time                                                     | `library/importer.py`                                                   |
| One import's progress and question: the state machine, with no Beets                  | `library/import_run.py`                                                 |
| The checks that refuse an answer's contents before anything changes                   | `library/answer_checks.py`                                              |
| The Beets import session, and the album task                                          | `library/session.py`, `album_task.py`                                   |
| Settling an album once it is saved: its review, what the answer does, and its result  | `library/settling.py`                                                   |
| The areas an import uses, and the library it writes to                                | `library/import_target.py`                                              |
| An album's review: its tags read from both files, and removing it                     | `library/review.py`, `removal.py`                                       |
| The tags a review can edit, each with its kind and range                              | `library/editable_tags.py`                                              |
| Saving a review's edits, and the steps of it that can fail                            | `library/review_edits.py`, `edit_steps.py`                              |
| The values those edits store, and moving the files whose paths they change            | `library/edit_values.py`, `edit_moves.py`                               |
| Putting everything back when saving them fails                                        | `library/edit_undo.py`                                                  |
| The refusals of edits to tags, before an album is added or in its review              | `library/edit_errors.py`                                                |
| Asking about one album until it is answered, looking it up again in between           | `library/relookup.py`                                                   |
| Edits to a waiting album's own tags, kept apart from its files until it is added      | `library/own_tag_edits.py`                                              |
| Each candidate, and what each option would store, worked out without writing          | `library/match_detail.py`                                               |
| Each option's duplicates, found without writing, and the answer's decision about them | `library/duplicates.py`                                                 |
| The albums chosen for an import: checking them, and the folders to hand to Beets      | `library/chosen_albums.py`                                              |
| Reading the inbox as Beets would: one reader for both uses                            | `library/inbox.py`                                                      |
| Listing the inbox as albums, and its folders as a tree                                | `library/inbox_listing.py`                                              |
| The saving record and its copy listener, and cleaning up after an interrupted import  | `library/saving.py`, `recovery.py`                                      |
| Deleting an album's files from the music area safely, for cleanup and removal         | `library/music_files.py`                                                |
| Strict models of the attributes read from Beets' objects                              | `library/fields.py`                                                     |
| Opening a Beets library, scoped to beets-ui, and the pinned Beets version             | `library/beets_db.py`                                                   |
| beets-ui's Beets configuration, and loading the plugins an import uses                | `library/config.py`                                                     |
| Paths as the API reports them: relative, with forward slashes                         | `library/paths.py`                                                      |
| A read-only connection to a library database                                          | `library/sqlite.py`                                                     |
| A path-free reason for an OS or other error                                           | `library/reasons.py`                                                    |

Two rules keep the layers apart:

- `models/` imports nothing else from `beets_ui`, which
  `tests/test_models_boundary.py` checks. Both the routes and the library
  adapter use its models, so a model in `openapi.json` has one home
  whichever side produces it. If it is in the HTTP contract, it is in
  `models/`, a convention checked in review.
- A route does not catch the adapter's errors, a convention checked in
  review. It lets them propagate to the
  handlers in `api/errors.py`, where each error code's status is written once,
  in `status_of`: an exhaustive `match` ending in `assert_never`, so a new
  code without a status is a type error. A route declares its error bodies
  with `responses=error_responses(...)`, which lists each body under the
  statuses of its codes, so `openapi.json` follows `status_of`. A handler
  renders an error with the body its route declares for that status, so an
  error the route does not declare fails, and its tests with it. An error
  reported by its code subclasses `CodedError` (`library/errors.py`), so a
  class that sets no code fails as the app starts, not as a bare 500. These
  are enforced: by the type check, `tests/test_error_codes.py` and startup.

By convention, checked in review, tests follow the subject they test: `test_api_<area>.py` for an endpoint,
split by subject when one grows (for example `test_api_import_answers.py`
and `test_api_import_answer_refusals.py`). Helpers that two test files need
go in a shared module (`tests/importing.py`) or a fixture in
`tests/conftest.py`.

## Splitting a module

A module has one reason to change. Split it when

- its docstring has to list unrelated jobs to say what it does; or
- a section of it has callers of its own, which use nothing else in the
  module.

Move the section to the module this document names for it. If no row fits,
add a module and a row in the same PR. Name the new module after its job,
never `importer_2.py` or `utils.py`.

A helper that a second module needs moves to a shared module, and both use
it. Do not copy it. The same goes for knowledge: an error code, a message or
a rule is written once, and everything else refers to it.

A refactor that a change needs goes in that change's PR, in its own commit,
before the feature commit.

## File length

`just check` runs `node engineering/check-file-length.ts`. It fails when a
`.py` file under `backend/src` is longer than 300 lines, or one under
`backend/tests` is longer than 500, and points to the splitting rule above.

The limits are a tripwire, not the splitting rule: a module that reaches one
has grown unnoticed. Do not raise a limit to make a change pass. The limits
are protected policy, and changing them needs the owner's explicit request.

Function size is checked by Ruff's complexity rules, at Ruff's defaults, on
`src/` only ([lint-rules.md](lint-rules.md#python-ruff--basedpyright)).

What the limits do not catch, which review has to:

- A file can meet its limit with an arbitrary split or crammed lines. This
  layout gives each split a home, and the reviewer checks that a split
  follows it.
- A short module can still do two jobs, or duplicate code or knowledge held
  elsewhere.
