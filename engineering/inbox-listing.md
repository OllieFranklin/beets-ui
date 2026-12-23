# Listing the inbox

How beets-ui lists the inbox as the albums an import will find, and which
folders can be imported. Read this before changing `list_inbox` or
`importable_albums` in `backend/src/beets_ui/library/inbox_listing.py`, or
`GET /api/inbox` (`api/inbox.py`). The reader the listing shares with the import, and the
import itself, are in [importing.md](importing.md).

`GET /api/inbox` lists the inbox as an import of all of it would find it
(`list_inbox`). It reads through the import's own reader, `read_albums` in
`inbox.py`, so the two can't disagree about which files make an album
or which are left out. It needs no library, and writes nothing.

The response is `Inbox` in `models/inbox.py`: the albums in the order the
import asks about them, the files in no album, and the folders as a tree,
each field described there. Two parts are beets-ui's own, not Beets':

- **Disc folders** are worked out next to Beets' grouping, because Beets also
  counts every folder below a disc (`CD1/Scans`) as the album's, and those
  are not discs. The page names disc folders as the server gives them, and
  works out nothing about Beets' folders itself.
- **The tree** has one item per album, at the first of its folders. Its other
  folders, and anything below them, are not in the tree; the page names them
  on the album's item.

## Which folders can be imported

`importable_albums` is the one place the rule is applied.
`POST /api/import` imports every album Beets finds in a folder and below
it. Beets' grouping depends on where it starts: a
multi-disc album's `CD1` imported alone is half the album, and sibling disc
folders (`Album Disc 1`, `Album Disc 2`) are one album only when their
parent is imported. So a folder can be imported only if at least one album
lies inside it and no album lies partly inside it. Beets reads the folders
below such a folder the same way whether it starts there or at the top of
the inbox: no disc folder is being joined to another as it enters the
folder or leaves it. So the albums the listing gives a folder are the
albums importing it finds; `test_api_inbox.py` imports several folders and
compares. The inbox itself is never offered, though the rule would allow
it: importing all of it in one go is a later story.

A folder that can't be imported says why, as a `NotImportableReason` code
the page turns into words. `name_not_usable` is checked as the import checks
it, with `resolve_folder`, so the listing never offers a folder the import
can't find by the name the listing reports.

The tree is built in one pass over the albums' folders (`_AlbumIndex`), so
its cost grows with the number of folders and their depth. 3,000 albums of
three folders each take about 0.4 s, plus the import's own check of each
folder that could be imported (about 0.45 ms a folder on Windows).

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
- An album that only the whole inbox holds can't be imported until the
  inbox can be: tracks loose in the inbox, or sibling disc folders at its
  top. The page says to put them in a folder of their own.
- A folder whose name is not valid UTF-8 (possible on Linux) is listed with
  its bytes escaped, and can't be imported until it is renamed.
