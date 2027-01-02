# Import review

How an import reviews each album it saves: what the review compares, editing
its tags, and keeping or removing the album. Read this before changing
`review.py`, `review_edits.py`, `editable_tags.py`, `removal.py` or the
`edit_*.py` modules in the library adapter, `models/review.py`, the review's wait
in `settling.py`, or the `keep` and `remove` answers. How an import
runs and waits for answers is in [importing.md](importing.md).

Once an album is saved, the import waits in its review before it goes on:
`GET /api/import` reports `"status": "reviewing"` with the review
(`models/review.py`), numbered as the album's question was. `keep` and
`remove` answer it.

- **Where it waits.** `AlbumTask.finalize` waits for the answer (`settle`
  in `settling.py`) before it calls Beets' own `finalize`. Beets' `manipulate_files` has copied the
  files, written their tags and run `import_task_files` by then, and
  `AlbumTask.manipulate_files` has deleted the record of the album being
  saved ([import-recovery.md](import-recovery.md)). So the album under
  review is fully saved, and a restart or a failure has nothing to clean
  up. The pipeline runs on one thread, so the next album is not read or
  looked up until the review is answered: holding the next album needs
  nothing more.
- **What it compares.** `review.py` reads each copy in the music area, and
  the inbox original it was copied from (noted before Beets copies it),
  with Beets' `Item.from_path`, which reads them with mediafile. It
  compares the tags Beets writes (`Item.writable_media_fields`), apart from
  lyrics, which come with the lyrics plugin. A value Beets reads as empty
  (an empty text, 0, false or no values) counts as no value. A tag of the
  album (`Album.item_keys`) that every track agrees on, both before and now,
  is listed once for the album; any other tag, on each track.
- **A file it cannot read is not a file with no tags.** Reading a file
  gives either its tags (`_Read`) or why it could not be read (`_Unread`),
  and a change is worked out only for a track whose original and copy were
  both read. A track either of whose files could not be read (the inbox
  may have changed since the album was read, and the copy since it was
  written) lists no tags, with the reason (`original_error`,
  `copy_error`), and is left out of the album's tags, which are compared
  over the other tracks. The page says "No tag changed." only where that is
  known, and says when the album's tags leave tracks out.
- **The release** is named only when the album was added with a release's
  tags, and is read from the album as saved, not from a file, which may be
  unreadable: added with its files' own tags, it has none, whatever
  `mb_albumid` its files carry. The page hides unchanged tags until asked.
- **Every album saved ends with a result.** From the moment it is saved,
  `settle` records what became of it: `imported` (kept),
  `removed`, or `failed`, whichever way it goes. `failed` is for a review
  that could not be built and a removal that failed, and `failure` says
  which. It says whether the
  album is still in the library (then nothing was deleted), which of its
  files were left in the music folder and why, and which albums it
  replaced, which are gone either way. The import then fails too, with a
  message saying the same. A kept album's result is recorded before
  Beets' `finalize` runs plugins' handlers, so one that fails still leaves
  the album reported as imported.
- **Keep** first saves any edits it carries ([Editing](#editing)), then
  reports the album as `imported`, and Beets' `finalize` runs as usual,
  after it.
- **Remove** works like `beet remove -d` for the album (`removal.py`). It
  first reads everything it needs: the album as stored now, its files and
  art, and the files every other album points at. Then its rows and its
  tracks' rows go, in one transaction, committed inside it: a failure,
  committing included, is rolled back, since Beets commits even then, and
  Beets' own commit as the transaction ends, with nothing left to commit,
  releases its lock (Beets 2.15 does not release it if that commit fails).
  `remove_album` never raises for a failure: it returns a `Removal`
  saying what became of the album. Then its tracks' files and its art
  are deleted, and the folders left empty in the music area pruned. A file
  outside the music area, in the inbox, or that another album points at is
  never deleted, as in the cleanup. Each file ends in one outcome: deleted,
  already missing, shared with another album (kept, silently), or left
  behind with a reason: outside the music area (a folder there links
  elsewhere), in the inbox, or not deleted, with the error. A file left
  behind fails the removal, named by its path in the music area, never a
  host path. Otherwise the album is reported as `removed`,
  naming any album it replaced: that one is gone already
  ([import-duplicates.md](import-duplicates.md)), and is not brought back.
  Beets' `finalize` is not run for it: with resuming and incremental imports
  forced off, it would only tell plugins that the album was imported.
- **A removal that fails** fails the import, with a `failed` result. If
  what it reads first cannot be read, or the rows cannot be removed, the
  album is still in the library and nothing is deleted. If a file is left
  behind, the rest are still deleted. Either way the library never keeps an
  album whose files have been deleted. An album whose rows have already
  gone (something else removed it during the review) fails as
  `album_gone`: not in the library, with none of its files deleted, since
  nothing says which files were its own any more.
- **Known limitation: killed during a removal.** If the process is killed
  after the rows are removed and before every file is deleted, the files
  not yet deleted stay in the music area, and nothing reports them: the
  album's record is gone by then, so a restart has nothing to clean up.
  Keeping a record of a removal for the cleanup to finish would fix this,
  if it proves worth it.
- **Stop and restarts.** Stop keeps the album, without any edits, and ends the import, and so
  does shutting down. A restart during the review needs nothing: there is no
  record. This matches what killing `beet import` would leave.

## Editing

`keep` can carry edits to the album's tags and to each track's, and saves
them before it goes on. Until then they are only on the page, so Stop, Remove
and closing the page discard them, and the server holds no half-edited album.

- **What can be edited** is in the review (`editable`, from
  `editable_tags.py`): every tag Beets writes to a file, with a value now or
  not, except `mb_albumid`, which says which release the album is, and
  lyrics. Each has a kind, from Beets' own type for it, a range if it is a
  number, and a level. An album's tag is set on every track, even where they
  disagreed; any other is set on one track.
- **Checked first.** `check_review_edits` (`answer_checks.py`) refuses the
  whole answer, with a code for each reason, before anything is written. It
  needs only the review, so the page could make the same checks. Editing
  needs every copy to be readable: what an unreadable one holds is unknown.
- **Only what you edit changes,** as with `beet modify`, with two exceptions.
  Editing `artist` or `albumartist` sets `artists` or `albumartists` to that
  one name, unless it is edited too, or the file would name both the old and
  the new artist. Sort names, credits and MusicBrainz IDs stay, unlike when
  the files' own tags are edited before adding
  ([question-revisions.md](question-revisions.md#editing-the-files-own-tags)).
  And `albumtype`, `mb_artistid` and `mb_albumartistid` are each kept in a
  file as the first value of their multi-valued tag, so editing one of a pair
  sets the other: writing one alone would be undone by the other's old value
  (`edit_values.py`). A new first value keeps the others each track has.
  Clearing it clears them all, or the next one would take its place.
- **Saving** (`save_edits` in `review_edits.py`) follows `beet modify`: set
  the tags, write them to the file, move it if its path changes, and store
  its row. A track with no edit is not written. Writing one writes all of
  its row's tags, as Beets always does, so a copy of an album added with its
  files' own tags also gets those Beets worked out as it was added, such as
  a missing album artist. A cleared tag is deleted under every name Beets
  reads it from, such as a barcode's `UPC`. Each edited tag is then read back,
  and the rows, the album's included, store what the file holds, since a
  format may round a number; the save fails if a cleared tag still has a value, or another has none. A
  file is moved only if the edits change the path Beets gives it, and the
  album's art goes with it (`edit_moves.py`). If another track still had the
  name it needs, as when two tracks swap, it moves again once all have moved.
  Beets removes the folders this empties.
- **All or nothing.** Beets logs a failed write and goes on, which would
  leave the library and the file disagreeing. Here each file to be changed is
  first copied to a hidden folder in the music area (`.beets-ui-edit-…`), and
  the rows change in one transaction, committed last. Art is copied there too,
  before it is moved. If any step fails, the commit included, the rows are
  rolled back (`discard_changes` in `beets_db.py`, which closes the
  connection if even that fails) and `put_back` (`edit_undo.py`) restores
  every file and the art. Each place a file may be moved to is noted before
  the move, because a plugin can fail after Beets has moved a file and before
  its row says so. Only those places are deleted, and none held a file, so
  one that was already there is never touched.
- **After a failed save** the album waits in its review again, read again
  from the files, with the reason in `save_error`, and the import does not
  fail, whatever went wrong. The page still holds the edits, so Keep can be
  pressed again: while they are saved, the status gives the review as
  `saving`, so the page never takes it down. The folder of copies is deleted
  only after a commit, or once every file is back. Otherwise `save_error`
  names it, and the files not put back. It also names any moved file that
  could not be deleted, though the original is back in its place.
- **Refused while saving.** A month without a year, or a day without a month,
  fails the save: a file can't hold it, and whether the edits leave one
  depends on each track's row. So does a path that a link leads into the
  inbox, which is never written, and an edit to a track the library no longer
  has.
- **On the page,** an album tag the tracks disagree on shows each of its
  values, and typing over them sets it everywhere. A track whose original
  can't be read lists no tags, so its tags can't be edited on the page,
  though the API would accept edits to them. A line break in a tag, such as
  `comments`, is lost if that tag is edited: its field holds one line.
- **Known limitation: killed during a save.** The rows are then as they were,
  but files may already have been written or moved, and the folder of copies
  is left in the music area. Nothing reports or repairs this. A record of a
  save for startup to undo would fix it, if it proves worth it.
