# Match detail

What an album's question says about each option: what adding the album with
a release, or with its files' own tags, would store, and why a release
matches as it does. Read this before changing what a question shows about
an option, `match_detail.py` in the library adapter or
`models/match_detail.py`. How the import waits for the answer is in
[importing.md](importing.md#waiting-for-an-answer).

Each option in the question says what adding the album with it would
store: the album's tags before (from the files) and after, each file with
the track it becomes (disc, number, title and artist before and after, and
its length beside the release's), the release's tracks with no file, and the
files with no track. `library/match_detail.py` works it out, and writes
nothing to do so:

- **On copies.** Each of the album's files is copied with `Item.copy`, an
  in-memory copy that is never stored or written. For a candidate, each
  matched file's copy gets the values Beets' `AlbumMatch.apply_metadata`
  would give it (`merged_pairs`, cleared first if `from_scratch` is set).
  Beets' own `ImportTask.align_album_level_fields` then aligns the album
  artist across the copies, run on a task that holds them and is never
  run. The album's tags are read from an `Album` built as
  `Library.add_album` builds it, never added, and updated as
  `apply_album_metadata` updates it. `media` is a track's tag in Beets, so
  it comes from the first file. A release's track with no file is shown
  with the values `TrackInfo.merge_with_album` gives it.
- **Before** is what the files' own tags (`ASIS`) would store, worked out
  the same way, so the own tags option changes nothing until they are
  edited. Once they are, its after is the edited copies
  ([question-revisions.md](question-revisions.md#editing-the-files-own-tags)), aligned as
  `RETAG` aligns them. A value Beets
  stores as empty (an empty string, or 0) is null, and a number among the
  album's tags (the year) is text.
- **Penalties** are Beets' `Distance.items()`: each named part of the
  distance, weighted, largest first, without the ones that are 0. Each is
  given as the percentage points it takes off the match, so they add up to
  100 minus the match, give or take rounding. A plugin can add names of its
  own.
- **The guarantee** is tested: adding a candidate, or the own tags, edited
  or not, stores in the library the values its question showed
  (`test_api_import_match_detail.py`). Values Beets sets after the add,
  such as `import.set_fields`, are not shown; beets-ui's configuration sets
  none.
