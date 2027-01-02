# Listing the inbox

How beets-ui lists the inbox as the albums an import will find. Read this
before changing `list_inbox` in
`backend/src/beets_ui/library/inbox_listing.py`, or
`GET /api/inbox` (`api/inbox.py`). The reader the listing shares with the import, and the
import itself, are in [importing.md](importing.md).

`GET /api/inbox` lists the inbox as an import of all of it would find it
(`list_inbox`). It reads through the import's own reader (`inbox.py`), so
the two can't disagree about which files make an album or which are left out. It needs no library, and writes nothing.

The response is `Inbox` in `models/inbox.py`: the albums in the order the
import asks about them, the files in no album, and the folders as a tree,
each field described there. Four parts are beets-ui's own, not Beets':

- **Disc folders** are worked out next to Beets' grouping, because Beets also
  counts every folder below a disc (`CD1/Scans`) as the album's, and those
  are not discs. The page names disc folders as the server gives them, and
  works out nothing about Beets' folders itself.
- **The tree** has one item per album, at the first of its folders. Its other
  folders, and anything below them, are not in the tree; the page names them
  on the album's item. An album of tracks loose in the inbox is at the
  inbox's own item, the tree's one top folder.
- **Mixed album tags** (`mixed_album_tags`) marks an album whose files
  disagree on their album tag: some differ, or some have none. Beets imports
  a folder of unrelated loose tracks as one album, and this is its sign. It
  is a warning, not a refusal: the inbox page shows it on the album, and
  again before the album is imported. A multi-disc album whose discs are
  tagged with different titles is marked too.
- **A usable name** (`name_usable`): an import names an album by its first
  folder ([importing.md](importing.md#chosen-albums)). A name that is not
  valid UTF-8 is reported with its bytes escaped, so the album can't be found
  by it. The import refuses it with the same check (`is_found_by_report` in
  `paths.py`).

## Choosing albums

The inbox page ticks albums one by one, or a folder at a time: ticking a
folder ticks every album whose item is at or below it, and a folder with only
some of them ticked shows as partly ticked. The kit's `Tree` works this out
([frontend.md](frontend.md#trees)). Any album can be ticked without the
others, so the page gives a folder that both starts an album and has other
albums below it a row of its own for the tracks in it. The page sends each
ticked album's first folder; which folders Beets then reads is the server's
to work out.

## How long it takes

Listing opens every file, as the import does. 2,000 files (200 albums of
9 tracks and a cover) took about 2.7 s in the development container, from
its own disk, and about 3.4 s on a Windows host (10.5 s on the first run, while the files were new). That is about
1.3 ms a file, so 20,000 files would take about half a minute. There is no
cache: the inbox is listed again each time the page loads (open question 15
in [the import design](../docs/design/import.md)).

## API errors

`GET /api/inbox` refuses with 503 `inbox_dir_not_configured` or
`inbox_dir_not_found`, the codes and messages `POST /api/import` gives for
the inbox (`inbox_dir` in `areas.py`). Messages never include a host path.

## Limitations

- Listing a large inbox is slow (see
  [How long it takes](#how-long-it-takes)), and nothing tells the page
  when the inbox changes: it shows what was there when it loaded.
- A folder whose name is not valid UTF-8 (possible on Linux) is listed with
  its bytes escaped, and can't be imported until it is renamed.
