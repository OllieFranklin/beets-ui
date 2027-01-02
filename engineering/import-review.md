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
  or a copy that can no longer be read is reported on its track
  (`original_error`, `copy_error`), with no values before or now. The
  release is named only when the album was added with a release's tags,
  and is read from the album as saved, not from a file, which may be
  unreadable: added with its files' own tags, it has none, whatever
  `mb_albumid` its files carry. If the review cannot be built at all, the import fails, saying the
  album is in the library and stays there. The page hides unchanged tags
  until asked.
- **Keep** reports the album as `imported`, and Beets' `finalize` runs as
  usual.
- **Remove** works like `beet remove -d` for the album (`removal.py`). It
  first reads everything it needs: the album as stored now, its files and
  art, and the files every other album points at. Then its rows and its
  tracks' rows go, in one transaction, rolled back if it
  fails, since Beets commits even then. Then its tracks' files and its art
  are deleted, and the folders left empty in the music area pruned. A file
  outside the music area, in the inbox, or that another album points at is
  never deleted, as in the cleanup. But unlike the cleanup, a copy kept
  because it is outside the music area (a folder there links elsewhere) or
  in the inbox fails the removal and is named as left behind, by its path
  in the music area, never a host path. One another album points at is
  skipped silently. Otherwise the album is reported as `removed`,
  naming any album it replaced: that one is gone already
  ([import-duplicates.md](import-duplicates.md)), and is not brought back.
  Beets' `finalize` is not run for it: with resuming and incremental imports
  forced off, it would only tell plugins that the album was imported.
- **A removal that fails** fails the import. If what it reads first cannot
  be read, or the rows cannot be removed, nothing is changed or deleted. A
  file already missing is skipped; a file that cannot be deleted, for any
  other reason, is named as left in the music area, and the rest are still
  deleted. Either way the library never keeps an album whose files have
  been deleted.
- **Known limitation: killed during a removal.** If the process is killed
  after the rows are removed and before every file is deleted, the files
  not yet deleted stay in the music area, and nothing reports them: the
  album's record is gone by then, so a restart has nothing to clean up.
  Keeping a record of a removal for the cleanup to finish would fix this,
  if it proves worth it.
- **Stop and restarts.** Stop keeps the album and ends the import, and so
  does shutting down. A restart during the review needs nothing: there is no
  record. This matches what killing `beet import` would leave.
