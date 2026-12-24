# Import recovery

How beets-ui keeps a record of the album an import is saving, and cleans up
an album an import left half-imported, after a restart or a failure. Read
this before changing `saving.py`, `recovery.py` or `backup.py` in the
library adapter, or the cleanup's report in `/api/import`. How an import
runs is in [importing.md](importing.md).

Saving an album takes several steps in Beets 2.15. After the answer,
`user_query` adds the album and its tracks to the library, with paths still pointing at the inbox
originals. `manipulate_files` then copies each file into the music area,
storing each track's new path straight after its copy, and finally sends
`import_task_files`, whose handlers (`fetchart`'s `cover.jpg`, `embedart`,
`scrub`; none of them is loaded yet) finish the album. A restart, a crash or a
failure anywhere in between leaves the album half-imported, and importing
it again finds it as a duplicate of the broken one. `beet import` has the
same gap.

The library alone cannot tell such an album apart: once its tracks point
into the music area it looks finished. Working out the copies' paths from
the path formats is not safe either: Beets adds a suffix when a path is
taken (`01 title.1.mp3`), so a worked-out path can be another album's file.
So beets-ui keeps its own record while each album saves.

- **The record** is a file in the config area, named in
  [data-locations.md](data-locations.md). `AlbumTask.add` writes it,
  naming the album's inbox folders, before Beets adds the album. In the same
  transaction as Beets' add, before it commits, it adds the album's ID,
  album artist and title. Beets commits a transaction even when an
  exception leaves it, so any failure in the add or in updating the record
  rolls the whole add back: the library never holds an album, or part of
  one, that the record does not name. The albums it replaces are added
  before Beets removes them ([import-duplicates.md](import-duplicates.md)); a record written
  before replacing was possible has none. Each copy's source and
  destination are added as Beets reports the copy finished (`item_copied`).
  The record is deleted when `manipulate_files` returns,
  after the last `import_task_files` handler. Each change writes a new file
  and renames it over the record, so a stopped
  process leaves the old record or the new one, never half of one. Paths
  are stored as their bytes, in base64, because a name may not be valid
  UTF-8.
- **Hearing about copies.** Beets sends events only to the listeners in
  `BeetsPlugin.listeners`. Beets 2.15 annotates `register_listener` so that
  no function type-checks against it, so `album_task.py` adds its listener to
  that registry directly. It is a listener, not a plugin. It finds the album being saved through a context
  variable set on the import's thread.
- **Cleanup** (`clean_up_interrupted` in `recovery.py`) runs at startup,
  after the migration, and on the import's thread as soon as an import
  fails. With no record it does nothing, and takes no backup. Otherwise it
  backs the library up, by `backup.py` as for a migration. It then deletes the copies the record lists and the album's
  art file, removes the folders in the music area left empty, removes the
  album and its tracks if Beets committed them, and deletes the record. The
  album's rows go last because they hold its art path and where its
  uncopied tracks would go: run again after stopping part-way, for example
  on a file it could not delete, the cleanup finds them and finishes the
  job.
- **What it never deletes or changes:** a file outside the music area, a file
  in the inbox, a file that a track or the art of another album points at
  (checked against the whole library after the removal), or a file the
  record does not list, other than the album's art file. A copy cut off
  half-way is not in the record, because Beets reports a copy only once it
  has finished. It is left in place: for each track whose copy is not
  recorded, the folder its path format gives is reported if it still exists.
  That folder is worked out only to be reported, never to delete anything.
- **Reporting.** The cleanup is logged, with each file deleted and the
  backup. After a restart, `GET /api/import` returns the album, with
  `"status": "interrupted"`, until the next import starts; a failed import
  reports it as `interrupted`. Either names its inbox folders (to import
  again), its album artist and title, whether the cleanup was done or failed
  and why, the folders that may hold a copy cut off half-way, and the albums
  it was replacing. Their files are gone, or partly gone: the cleanup does
  not touch them, and cannot bring them back.
- **Failure is safe.** A failed cleanup is logged and reported; the app
  starts, and the record and any backup are kept. While the record exists,
  `POST /api/import` is refused with 409 `cleanup_pending`, because the
  album would be found as a duplicate. A restart tries again. A library that
  needs migrating is not cleaned up: Beets would migrate it on opening it
  for writing.
- **An unreadable record** (truncated by a disk error, say) would fail every
  restart the same way, so it is moved aside, under a new name, and imports
  go on. The cleanup is
  reported as failed, naming that file: the album it named was not cleaned
  up, and may still be in the library. If it cannot be moved, imports stay
  refused until it is deleted by hand.
