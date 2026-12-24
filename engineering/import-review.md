# Import review

How an import reviews each album it saves: what the review compares, and
keeping or removing the album. Read this before changing `review.py` or
`removal.py` in the library adapter, `models/review.py`, the review's wait
in `AlbumTask.finalize`, or the `keep` and `remove` answers. How an import
runs and waits for answers is in [importing.md](importing.md).

Once an album is saved, the import waits in its review before it goes on:
`GET /api/import` reports `"status": "reviewing"` with the review
(`models/review.py`), numbered as the album's question was. `keep` and
`remove` answer it.

- **Where it waits.** `AlbumTask.finalize` waits for the answer before it
  calls Beets' own `finalize`. Beets' `manipulate_files` has copied the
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
  is listed once for the album; any other tag, on each track. An original
  that can no longer be read is reported on its track, with no values
  before. The page hides unchanged tags until asked.
- **Keep** reports the album as `imported`, and Beets' `finalize` runs as
  usual.
- **Remove** works like `beet remove -d` for the album (`removal.py`): its
  rows and its tracks' rows go first, in one transaction, rolled back if it
  fails, since Beets commits even then. Then its tracks' files and its art
  are deleted, and the folders left empty in the music area pruned. A file
  outside the music area, in the inbox, or that another album points at is
  never deleted, as in the cleanup. The album is reported as `removed`,
  naming any album it replaced: that one is gone already
  ([import-duplicates.md](import-duplicates.md)), and is not brought back.
  Beets' `finalize` is not run for it: with resuming and incremental imports
  forced off, it would only tell plugins that the album was imported.
- **A removal that fails** fails the import. If the rows cannot be removed,
  nothing is deleted. If a file cannot be deleted, the rest still are, and
  the failure names each file left in the music area. Either way the
  library never keeps an album whose files have been deleted.
- **Stop and restarts.** Stop keeps the album and ends the import, and so
  does shutting down. A restart during the review needs nothing: there is no
  record. This matches what killing `beet import` would leave.
