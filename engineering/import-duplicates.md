# Import duplicates

How an import finds the albums already in the library that an album being
imported would duplicate, and replaces them or keeps both, as the answer
decides. Read this before changing that, `duplicates.py` in the library
adapter or `models/duplicates.py`. How the import waits for the answer is in
[importing.md](importing.md#waiting-for-an-answer).

Beets finds an album already in the library as a duplicate of the album being
imported by the album artist and album that the chosen option gives it
(`duplicate_keys`), with `ImportTask.find_duplicates`, straight after
`choose_match` returns, on the same thread. Because the answer depends on the
option, `duplicates.py` asks the same question for each option while the
album waits: it sets the task's choice to the option, as Beets does once the
album is answered, calls `find_duplicates`, and puts the choice back. Beets
builds the album it queries with in memory, so nothing is written. Each
candidate, and the files' own tags, lists what it found (`ExistingAlbum`:
album artist, album, year, track count, formats, when it was added). The
files' own tags, once edited, are tried with the edits, on a task holding
edited copies of the files
([question-revisions.md](question-revisions.md#editing-the-files-own-tags)), so the answer
decides about the albums the edited tags duplicate.

- **Deciding.** An `apply` or `as_is` answer whose option has duplicates must
  give `duplicate_action`, `replace` or `keep_both`; one whose option has
  none must not (409 `duplicate_action_required`, `duplicate_action_not_needed`).
  Skip stays the way to leave the album out. The answer's action, and the
  IDs of the albums the question listed, are kept on the task.
- **Answering Beets.** `get_duplicate_action` returns `REMOVE` for replace and
  `KEEP` for keep both, unless Beets found an album the question did not list,
  as when one was added to the library after it was asked. Then it returns
  `SKIP`, and the album is reported as `skipped_duplicate`, rather than
  guessing. An album the question listed that has gone since needs nothing.
- **Replacing.** Beets removes the old albums in `manipulate_files`, after the
  new album is added and before its files are copied: their rows, and their
  tracks' files and art inside the music area, each deleted and its folders
  pruned (`_delete_library_file`). Files outside the music area are left.
  Before Beets removes them, `AlbumTask.remove_duplicates` adds each album's
  ID, album artist and title to the record of the album being saved
  ([importing.md](importing.md#interrupted-imports)).
- **Results.** An imported album's result, and its review, name the albums
  it replaced or was kept beside (`DuplicateOutcome`).
- **Removing it in the review** does not bring back an album it replaced:
  the replace happened before it was saved, and its files are gone. The
  review warns, and so does the confirmation to remove it, and the removed
  album's result names the album as gone
  ([importing.md](importing.md#the-review)). Carrying out the replace only
  on Keep would mean changing when Beets removes duplicates, inside its
  pipeline.

Merge and upgrade, Beets' other actions, are not offered (open questions 11
and 17 in [docs/design/import.md](../docs/design/import.md#open-questions)).
