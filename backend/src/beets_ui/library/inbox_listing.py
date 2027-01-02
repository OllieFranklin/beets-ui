"""List the inbox as the albums an import of it would find, and its folders
as a tree.

The listing reads through the import's own reader (``inbox.py``), so the
albums listed are the albums the import finds. See
engineering/inbox-listing.md.
"""

from collections import defaultdict
from pathlib import Path, PurePosixPath
lazy from collections.abc import Iterator, Sequence

from beets_ui.library.fields import ListedItem
from beets_ui.library.inbox import NoAudio, ReadAlbum, read_albums
from beets_ui.library.paths import is_found_by_report, relative_report
from beets_ui.models.inbox import Inbox, InboxAlbum, InboxFolder
lazy from beets_ui.models.left_out import LeftOutFile

_INBOX = "."
"""The inbox itself, as the listing reports it: the tree's one top folder."""


def list_inbox(inbox_dir: Path) -> Inbox:
    """The albums in ``inbox_dir``, in import order, and its folders as a tree.

    Every file is opened, as the import opens it.
    """
    inbox = inbox_dir.resolve()
    albums: list[InboxAlbum] = []
    loose: list[LeftOutFile] = []
    for found in read_albums(inbox):
        match found:
            case ReadAlbum():
                albums.append(_album(found, inbox))
            case NoAudio():
                loose.extend(found.left_out)
    return Inbox(albums=albums, left_out=loose, folders=_tree(albums, loose))


def _album(found: ReadAlbum, inbox: Path) -> InboxAlbum:
    fields = [ListedItem.model_validate(item) for item in found.items]
    discs = {item.disc for item in fields if item.disc}
    folders = [relative_report(folder, inbox) for folder in found.folders]
    return InboxAlbum(
        folders=folders,
        disc_folders=_disc_folders(folders),
        track_count=len(found.items),
        formats=sorted({item.format for item in fields}),
        disc_count=max(len(discs), 1),
        left_out=found.left_out,
        name_usable=is_found_by_report(found.folders[0], inbox),
        mixed_album_tags=len({item.album for item in fields}) > 1,
    )


def _disc_folders(folders: Sequence[str]) -> list[str]:
    """An album's disc folders, if each disc is a folder.

    Beets joins disc folders in two ways: folders beside each other
    (``Set Disc 1``, ``Set Disc 2``), the first of which is the album's
    first folder, or folders right below the album's first folder (``CD1``,
    ``CD2``). It also adds every folder below a disc folder, such as
    ``CD1/Scans``, to the album's folders: those are not discs.
    """
    first, *rest = folders
    if first != _INBOX:
        beside = [path for path in folders if _parent(path) == _parent(first)]
        if len(beside) > 1:
            return beside
    return [path for path in rest if _parent(path) == first]


def _parent(path: str) -> str:
    return str(PurePosixPath(path).parent)


def _self_and_above(path: str) -> Iterator[str]:
    """``path`` and the folders above it, up to the inbox."""
    yield path
    yield from (str(parent) for parent in PurePosixPath(path).parents)


def _tree(albums: Sequence[InboxAlbum], loose: Sequence[LeftOutFile]) -> list[InboxFolder]:
    """The folders holding an album or a file left out, with the folders
    above them, as a tree under the inbox itself.

    The inbox is the tree's one top folder, ``.``, so an album of tracks
    loose in it has a place. An empty inbox has no tree.

    An album is one item, at the folder where it starts. Its other folders,
    such as a multi-disc album's ``CD1`` and ``CD2`` or its second disc's
    sibling folder, and anything below them, are left out of the tree: the
    album stands for them. Files in no album below them are still listed in
    the inbox's ``left_out``.
    """
    if not albums and not loose:
        return []
    starts = {album.folders[0]: position for position, album in enumerate(albums)}
    parts = {folder for album in albums for folder in album.folders[1:]}
    files = [file for album in albums for file in album.left_out] + list(loose)
    held = [album.folders[0] for album in albums] + [_parent(file.path) for file in files]
    paths = {folder for path in held for folder in _self_and_above(path)}
    paths = {path for path in paths if not any(f in parts for f in _self_and_above(path))}
    children: defaultdict[str, list[str]] = defaultdict(list)
    for path in sorted(paths - {_INBOX}):
        children[_parent(path)].append(path)

    def folder(path: str) -> InboxFolder:
        return InboxFolder(
            path=path,
            name="Inbox" if path == _INBOX else PurePosixPath(path).name,
            album=starts.get(path),
            folders=[folder(child) for child in children[path]],
        )

    return [folder(_INBOX)]
