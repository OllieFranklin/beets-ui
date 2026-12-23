"""List the inbox as the albums an import of it would find, and say which
folders can be imported on their own.

The listing reads through the import's own reader (``inbox.py``), so the
albums listed are the albums the import finds. See
engineering/inbox-listing.md.
"""

import os
from pathlib import Path, PurePosixPath
lazy from collections.abc import Sequence

from beets.library import Item

from beets_ui.library.fields import ItemFormat
from beets_ui.library.inbox import NoAudio, ReadAlbum, read_albums
from beets_ui.library.paths import relative_report
from beets_ui.models.inbox import Inbox, InboxAlbum, InboxFolder
lazy from beets_ui.models.imports import LeftOutFile


def list_inbox(inbox_dir: Path) -> Inbox:
    """The albums in ``inbox_dir``, in import order, and its folders as a tree.

    Every file is opened, as the import opens it.
    """
    inbox = inbox_dir.resolve()
    albums: list[InboxAlbum] = []
    loose: list[LeftOutFile] = []
    for found in read_albums(os.fsencode(inbox), inbox, Item):
        match found:
            case ReadAlbum():
                albums.append(_album(found, inbox))
            case NoAudio():
                loose.extend(found.left_out)
    return Inbox(albums=albums, left_out=loose, folders=_tree(albums, loose))


def importable_albums(folder: str, albums: Sequence[InboxAlbum]) -> list[int] | None:
    """The positions of the albums importing ``folder`` would import, or None
    if it cannot be imported on its own.

    Importing a folder imports every album Beets finds in it. An album with
    folders both inside and outside it, such as a multi-disc album when one
    disc's folder is chosen, would be split into two half-albums, so such a
    folder cannot be imported. Neither can a folder with no album in it.
    Below a folder that splits no album, Beets finds the same albums as when
    it reads the whole inbox, so these are the albums the import finds.
    """
    inside: list[int] = []
    for position, album in enumerate(albums):
        within = [_is_within(path, folder) for path in album.folders]
        if all(within):
            inside.append(position)
        elif any(within):
            return None
    return inside or None


def _album(found: ReadAlbum, inbox: Path) -> InboxAlbum:
    fields = [ItemFormat.model_validate(item) for item in found.items]
    discs = {item.disc for item in fields if item.disc}
    return InboxAlbum(
        folders=[relative_report(folder, inbox) for folder in found.folders],
        track_count=len(found.items),
        formats=sorted({item.format for item in fields}),
        disc_count=max(len(discs), 1),
        left_out=found.left_out,
    )


def _is_within(path: str, folder: str) -> bool:
    return path == folder or path.startswith(f"{folder}/")


def _tree(albums: Sequence[InboxAlbum], loose: Sequence[LeftOutFile]) -> list[InboxFolder]:
    """The folders holding an album or a file left out, with the folders
    above them, as a tree under the inbox itself.

    The inbox is the tree's one top folder, ``.``, so an album of tracks
    loose in it has a place. It can't be imported: importing the whole inbox
    is a later story.

    An album is one item, at the folder where it starts. Its other folders,
    such as a multi-disc album's ``CD1`` and ``CD2`` or its second disc's
    sibling folder, and anything below them, are left out of the tree: the
    album stands for them. Files in no album below them are still listed in
    the inbox's ``left_out``.
    """
    starts = {album.folders[0]: position for position, album in enumerate(albums)}
    parts = [folder for album in albums for folder in album.folders[1:]]
    files = [file for album in albums for file in album.left_out] + list(loose)
    held = [album.folders[0] for album in albums] + [
        str(PurePosixPath(file.path).parent) for file in files
    ]
    paths: set[str] = set()
    for path in held:
        paths.update(str(parent) for parent in (PurePosixPath(path), *PurePosixPath(path).parents))
    paths.discard(".")
    paths = {path for path in paths if not any(_is_within(path, part) for part in parts)}

    def folder(path: str) -> InboxFolder:
        importable = importable_albums(path, albums)
        return InboxFolder(
            path=path,
            name=PurePosixPath(path).name,
            importable=importable is not None,
            album=starts.get(path),
            albums=importable or [],
            folders=children(path),
        )

    def children(parent: str) -> list[InboxFolder]:
        return [folder(path) for path in sorted(paths) if str(PurePosixPath(path).parent) == parent]

    if not albums and not loose:
        return []
    return [
        InboxFolder(
            path=".",
            name="Inbox",
            importable=False,
            album=starts.get("."),
            albums=[],
            folders=children("."),
        )
    ]
