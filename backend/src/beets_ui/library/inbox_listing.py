"""List the inbox as the albums an import of it would find, and say which
folders can be imported on their own, and why the others can't.

The listing reads through the import's own reader (``inbox.py``), so the
albums listed are the albums the import finds. See
engineering/inbox-listing.md.
"""

import os
import posixpath
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
lazy from collections.abc import Iterator, Sequence

from beets.library import Item

from beets_ui.library.fields import ItemFormat
from beets_ui.library.import_errors import ImportFolderNotFoundError, InvalidImportFolderError
from beets_ui.library.inbox import NoAudio, ReadAlbum, read_albums, resolve_folder
from beets_ui.library.paths import relative_report
from beets_ui.models.inbox import Inbox, InboxAlbum, InboxFolder, NotImportableReason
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
    for found in read_albums(os.fsencode(inbox), inbox, Item):
        match found:
            case ReadAlbum():
                albums.append(_album(found, inbox))
            case NoAudio():
                loose.extend(found.left_out)
    return Inbox(albums=albums, left_out=loose, folders=_tree(albums, loose, inbox))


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
    index = _AlbumIndex.of(albums)
    return None if folder in index.split else index.inside.get(folder)


@dataclass
class _AlbumIndex:
    """For every folder, the albums wholly inside it, in import order, and
    whether it holds part of an album and not the rest.

    Built in one pass over the albums' folders, so the tree's cost grows with
    the folders' number and depth, not with their number squared.
    """

    inside: dict[str, list[int]] = field(default_factory=dict[str, list[int]])
    split: set[str] = field(default_factory=set[str])

    @classmethod
    def of(cls, albums: Sequence[InboxAlbum]) -> _AlbumIndex:
        index = cls()
        inside: defaultdict[str, list[int]] = defaultdict(list)
        for position, album in enumerate(albums):
            # The album lies wholly inside the folder holding all its folders,
            # and every folder above that; it is split by any folder between
            # that one and one of its own.
            common = _common_folder(album.folders)
            for folder in _self_and_above(common):
                inside[folder].append(position)
            for path in album.folders:
                for folder in _self_and_above(path):
                    if folder == common:
                        break
                    index.split.add(folder)
        index.inside = dict(inside)
        return index


def _album(found: ReadAlbum, inbox: Path) -> InboxAlbum:
    fields = [ItemFormat.model_validate(item) for item in found.items]
    discs = {item.disc for item in fields if item.disc}
    folders = [relative_report(folder, inbox) for folder in found.folders]
    return InboxAlbum(
        folders=folders,
        disc_folders=_disc_folders(folders),
        track_count=len(found.items),
        formats=sorted({item.format for item in fields}),
        disc_count=max(len(discs), 1),
        left_out=found.left_out,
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


def _common_folder(paths: Sequence[str]) -> str:
    """The deepest folder holding all of ``paths``."""
    # posixpath, not os.path: the listing's paths have forward slashes on
    # every platform.
    return posixpath.commonpath(paths) or _INBOX


def _tree(
    albums: Sequence[InboxAlbum], loose: Sequence[LeftOutFile], inbox: Path
) -> list[InboxFolder]:
    """The folders holding an album or a file left out, with the folders
    above them, as a tree under the inbox itself.

    The inbox is the tree's one top folder, ``.``, so an album of tracks
    loose in it has a place. It can't be imported: importing the whole inbox
    is a later story. An empty inbox has no tree.

    An album is one item, at the folder where it starts. Its other folders,
    such as a multi-disc album's ``CD1`` and ``CD2`` or its second disc's
    sibling folder, and anything below them, are left out of the tree: the
    album stands for them. Files in no album below them are still listed in
    the inbox's ``left_out``.
    """
    if not albums and not loose:
        return []
    index = _AlbumIndex.of(albums)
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
        reason = _not_importable(path, index, inbox)
        return InboxFolder(
            path=path,
            name="Inbox" if path == _INBOX else PurePosixPath(path).name,
            importable=reason is None,
            not_importable=reason,
            album=starts.get(path),
            albums=index.inside.get(path, []) if reason is None else [],
            folders=[folder(child) for child in children[path]],
        )

    return [folder(_INBOX)]


def _not_importable(path: str, index: _AlbumIndex, inbox: Path) -> NotImportableReason | None:
    """Why ``POST /api/import`` can't import ``path`` on its own, or None."""
    if path == _INBOX:
        return "whole_inbox"
    if path in index.split:
        return "part_of_album_at_top" if _parent(path) == _INBOX else "part_of_album"
    if path not in index.inside:
        return "no_album"
    try:
        resolve_folder(inbox, path)
    except InvalidImportFolderError, ImportFolderNotFoundError:
        return "name_not_usable"
    return None
