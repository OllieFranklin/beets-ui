# Question revisions

How an answer changes a waiting album's question instead of deciding about
it: looking the album up again (a search, a release ID or a rescan), or
editing its files' own tags. Either way it waits again with a new revision.
Read this before changing those answers, `relookup.py` or `own_tag_edits.py`
in the library adapter. How the import waits for an answer, and the answers
that decide, are in [importing.md](importing.md#waiting-for-an-answer).

## Looking up again

Three answers look the waiting album up again instead of deciding about it,
as `beet`'s prompt loop does: `search` with an artist and an album,
`release_id` with a release ID or link, and `rescan`. `choose_match` hands
the album to `AlbumQuestionLoop` (`relookup.py`), which asks, looks up on
the import's thread when the answer says so, and asks again, until an
answer decides. Meanwhile the import is `running`, and its status's
`looking_up` holds the question as it was, so the page can keep showing
it with no answer allowed. The album keeps its number.

- **Search and release ID** call Beets' `tag_album` with the album's files
  and the artist and album (Beets searches only with both) or the ID. A
  release ID is refused at once, with `invalid_release_id`, unless a loaded
  metadata source reads it, by Beets' `extract_release_id` with the
  source's name, as MusicBrainz' own lookup does; a blank artist or album is
  refused with `blank_search`. If the lookup finds a release, its results
  replace the candidates. If it finds none or fails, the candidates are
  kept, and the question's `kept` says why, with the failure as
  `lookup_error` would name it.
- **Rescan** reads the files directly in the album's folders again with
  the same reader (`reread_album` in `inbox.py`), so the same files are
  left out for the same reasons, without grouping the folder again. The
  task's files are replaced (and Beets' cached `source`, their tags for a
  lookup, dropped), and the album is looked up as at first, through
  `AlbumTask.lookup_candidates`; its results always replace the candidates.
  A folder with no file that can be imported keeps the album as it was,
  and `kept` lists the files found.
- **Origin.** Each candidate says how it was found: `lookup` (also after a
  rescan), `search` or `release_id`.
- **Duplicates** are worked out again for every revision of the question,
  because a search or a rescan changes the options, and the answer's
  decision is about the duplicates of the revision it answered.
- **The revision.** Each question carries a `revision`, from 1, that goes
  up whenever its candidates are replaced, which a rescan always does, and
  whenever the files' own tags are edited.
  `apply`, `as_is` and `edit_own_tags` name it as well as the album, and
  any of them for an earlier revision is refused with
  `revision_not_current`: a candidate's index from an old list never picks
  one from the new list, and the files' own tags are never added, or
  edited, as they were before a rescan or another edit. The other answers
  do not name it: none adds the album or changes what it would store.

## Editing the files' own tags

With no release to take tags from, the files' own tags are the album's
identity, so they can be corrected before the album is added: the album
artist, album and year, and each track's title, artist, track number and
disc number, which make the album's path and later its lyrics and art
lookups. The `edit_own_tags` answer gives the fields to change, the album's
under `album_tags` and each track's under `tracks`, keyed by its file's
path as `own_tags` reports it. A field left out is unchanged (Pydantic's
`MISSING`, so the schema says so). The answer is checked under the lock,
as the others are, so a refused one changes nothing: a blank album artist,
album, title or artist is refused with `blank_tag`, a year, track or disc
number below 1 or above its maximum with `invalid_number` (null clears
it), and a file the album
does not have with `track_not_found`.

- **Kept apart.** `AlbumQuestionLoop` keeps the edits in `OwnTagEdits`
  (`own_tag_edits.py`), adding each answer's to those before, and asks
  again with a new revision; nothing is looked up. Meanwhile the status's
  `editing` holds the question as it was, as `looking_up` does for a
  lookup. The album's files keep the tags read from the inbox, so the
  candidates, matched against them, are unchanged. To show the edits, they
  are applied to copies (`Item.copy`): first the tracks' edits; then the
  album artist is set on every track as `ASIS` would set it, so that where
  the files have none it comes from the edited track artists, various
  artists still recognised; then the album's edits. Then each tag that follows from one the edits or the alignment
  changed in a file is set with it, or the copies would keep what the file
  said: a changed year clears the month and day; a changed artist or album
  artist becomes its multi-valued tag alone (`artists`, `albumartists`;
  empty for no name) and
  clears the sort, credit and MusicBrainz ID tags that named the one
  before; an empty `albumartists` becomes the album artist; and every
  track's compilation flag, which picks the album's folder, is set from
  the final album artist, whatever its file or the alignment said: true
  only for Beets' `va_name`, "Various Artists". `own_tags`
  compares the copies with the files' tags, and `own_tags_edited` says
  whether they differ from what adding the files' own tags would store in
  any file, as the album tags shown come from the first file only
  ([match-detail.md](match-detail.md)). The compilation flag is not
  compared: it follows the album artist, which is, and `ASIS` clears it on
  an album whose files all name "Various Artists", so comparing it would
  make such an album look edited. `own_tags_duplicates` is
  found with them, on a task that holds the copies.
- **Adding with them.** `as_is` with edits that change anything answers
  Beets with `RETAG`, "add the items' tags as they are now", as Beets' own
  `edit` plugin does, after setting the edits on the album's files the same
  way, and forgetting Beets' cached `source`, which `find_duplicates` reads.
  Only `RETAG` makes `manipulate_files` write the tags into the copies:
  with `ASIS` the edits would reach the library but not the files.
  `AlbumTask` skips Beets' alignment for `RETAG`, which would fill empty
  album artist tags from the first track's artist: the files already have
  every tag set, so the album is stored as the question showed it. Edits that change nothing add the album with `ASIS`,
  as unedited. The inbox is never written: only the copies are.
- **Discarded** by skip, stop and rescan, which reads the files again:
  nothing was written, so the files' own tags are as they were.

## Consequences and limitations

- A release ID is read by `extract_release_id` with the name of each
  loaded source, not by the source's own `_extract_id`, which Beets keeps
  private. A future source that reads IDs its own way would need its name
  in Beets' patterns. Only `musicbrainz` is loaded today.
- A rescan does not group the inbox again: files moved to another folder
  are not found, and the album's folders are read as they were found.
- The compilation flag, and the artists' multi-valued, sort, credit and
  MusicBrainz ID tags, are never shown and cannot be edited. The flag
  follows the album artist, and the others are set only as a changed tag
  implies; otherwise they are stored as the files have them. So a corrected artist loses its sort name and ID, which
  are not guessed again.
- A year is refused outside 1 to 9999, and a track or disc number outside
  1 to 65535, the most MP4 holds. A number too large for a format would
  fail the write only when the album is saved, and with `replace` that
  comes after the albums being replaced are removed (`manipulate_files`),
  so they would be lost. A new format holding less would need a lower
  maximum.
