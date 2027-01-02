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
number below 1 with `invalid_number` (null clears it), and a file the album
does not have with `track_not_found`.

- **Kept apart.** `AlbumQuestionLoop` keeps the edits in `OwnTagEdits`
  (`own_tag_edits.py`), adding each answer's to those before, and asks
  again with a new revision; nothing is looked up. Meanwhile the status's
  `editing` holds the question as it was, as `looking_up` does for a
  lookup. The album's files keep the tags read from the inbox, so the
  candidates, matched against them, are unchanged. To show the edits, they
  are applied to copies (`Item.copy`): first aligned as `ASIS` would align
  them, setting the album artist and compilation flag on every track, then
  edited. The tags that follow from an edited one are set with it, or
  `RETAG` would write them from the files or fill them from the first
  track: a changed year clears the month and day; an edited album artist
  sets the compilation flag (true only for Beets' `va_name`, "Various
  Artists"), which picks the album's folder; and the multi-valued
  `albumartists` becomes the album artist alone when it is edited or the
  files have none. `own_tags` compares those with the files' tags
  ([match-detail.md](match-detail.md)), and `own_tags_duplicates` is
  found with them, on a task that holds the copies.
- **Adding with them.** `as_is` with edits that change anything answers
  Beets with `RETAG`, "add the items' tags as they are now", as Beets' own
  `edit` plugin does, after setting the edits on the album's files the same
  way, and forgetting Beets' cached `source`, which `find_duplicates` reads.
  Only `RETAG` makes `manipulate_files` write the tags into the copies:
  with `ASIS` the edits would reach the library but not the files. `RETAG`
  takes the album artist from the first track, which already has the one
  `ASIS` would choose, or the edited one, so the album is stored as the
  question showed it. Edits that change nothing add the album with `ASIS`,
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
- The compilation flag and the multi-valued `albumartists` and `artists`
  are never shown and cannot be edited. Each is set only as the edits
  imply; otherwise it is stored as `ASIS` or the files have it. Nor is a
  MusicBrainz album artist ID cleared when the album artist is edited.
- A number is refused only below 1. Whether a format's tag can hold a
  large one is left to the write when the album is saved; a write that
  fails fails the import, and the album is cleaned up.
