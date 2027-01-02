# Import review

How an import reviews each album it saves: what the review compares, and
keeping or removing the album. Read this before changing `review.py` or
`removal.py` in the library adapter, `models/review.py`, the review's wait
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
- **Keep** reports the album as `imported`, and Beets' `finalize` runs as
  usual, after it.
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
- **Stop and restarts.** Stop keeps the album and ends the import, and so
  does shutting down. A restart during the review needs nothing: there is no
  record. This matches what killing `beet import` would leave.
