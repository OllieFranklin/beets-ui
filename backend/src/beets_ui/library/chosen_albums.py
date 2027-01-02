"""Check the albums chosen for an import against the inbox as it is now, and
work out the folders to hand to Beets for them.

An album is named by the folder it starts in, as the listing reports it
(``inbox_listing.py``). A name is only ever compared with the albums found
in the inbox, never opened as a path. See engineering/importing.md.
"""

import os
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
lazy from collections.abc import Iterator, Mapping, Sequence

from beets.importer.tasks import albums_in_dir

from beets_ui.library.import_errors import (
    AlbumNameNotUsableError,
    AlbumNotInInboxError,
    AlbumRepeatedError,
    NoAlbumsChosenError,
)
from beets_ui.library.inbox import has_audio
from beets_ui.library.paths import is_found_by_report, relative_report


@dataclass(frozen=True)
class ChosenAlbums:
    """The albums to import, and only those."""

    names: list[str]
    """The folder each starts in, as the API reports it, in import order."""
    starts: list[bytes]
    """The same folders, as Beets finds them, in the same order."""
    folders: list[bytes]
    """The folders to hand to Beets, in import order. Together they hold every
    chosen album whole. They can hold albums not chosen too, which the import
    drops (``read_tasks``).
    """


def choose_albums(inbox_dir: Path, names: Sequence[str]) -> ChosenAlbums:
    """The albums of ``inbox_dir`` called ``names``, in import order.

    Raises :class:`NoAlbumsChosenError` if there are none,
    :class:`AlbumRepeatedError` if a name comes twice,
    :class:`AlbumNotInInboxError` if no album starts in a folder by that name,
    and :class:`AlbumNameNotUsableError` if one does, but can't be found by it.
    """
    if not names:
        raise NoAlbumsChosenError
    for name, times in Counter(names).items():
        if times > 1:
            raise AlbumRepeatedError(name)
    inbox = inbox_dir.resolve()
    groups = [
        _Group(tuple(Path(os.fsdecode(folder)) for folder in folders), tuple(paths), inbox)
        for folders, paths in albums_in_dir(os.fsencode(inbox))
    ]
    by_name = {relative_report(group.start, inbox): group for group in groups}
    for name in names:
        group = by_name.get(name)
        if group is None or not group.is_album:
            raise AlbumNotInInboxError(name)
        if not is_found_by_report(group.start, inbox):
            raise AlbumNameNotUsableError(name)
    wanted = set(names)
    chosen = {name: group for name, group in by_name.items() if name in wanted}
    return ChosenAlbums(
        names=list(chosen),
        starts=[group.start for group in chosen.values()],
        folders=[os.fsencode(folder) for folder in _folders_for(chosen, groups, inbox)],
    )


@dataclass(frozen=True)
class _Group:
    """Folders Beets groups as one album, and the files in them."""

    folders: tuple[Path, ...]
    paths: tuple[bytes, ...]
    inbox: Path

    @property
    def start(self) -> bytes:
        return os.fsencode(self.folders[0])

    @cached_property
    def is_album(self) -> bool:
        """Whether any of its files can be imported. Opens them only until one can."""
        return has_audio(self.paths, self.inbox)

    @property
    def common(self) -> Path:
        """The deepest folder holding all of its folders."""
        return Path(os.path.commonpath(self.folders))


def _folders_for(chosen: Mapping[str, _Group], groups: Sequence[_Group], inbox: Path) -> list[Path]:
    """The folders to hand to Beets for ``chosen``: for each album, the highest
    folder whose albums are all chosen, or, if there is none, the lowest that
    splits no album.

    A folder splits an album that has folders both inside and outside it, such
    as one of two disc folders side by side: read from there, Beets would make
    a half-album of it. Below a folder that splits none, Beets finds the same
    albums as when it reads the whole inbox.
    """
    inside: defaultdict[Path, list[_Group]] = defaultdict(list)
    split: set[Path] = set()
    for group in groups:
        for folder in _up_to(group.common, inbox):
            inside[folder].append(group)
        for path in group.folders:
            for folder in _up_to(path, inbox):
                if folder == group.common:
                    break
                split.add(folder)
    names = {group.start for group in chosen.values()}

    def all_chosen(folder: Path) -> bool:
        return all(group.start in names or not group.is_album for group in inside[folder])

    found: dict[Path, None] = {}
    for group in chosen.values():
        folder, *above = (path for path in _up_to(group.common, inbox) if path not in split)
        for higher in above:
            if not all_chosen(higher):
                break
            folder = higher
        found[folder] = None
    # One that another holds would be read twice.
    return [folder for folder in found if not any(above in found for above in folder.parents)]


def _up_to(folder: Path, inbox: Path) -> Iterator[Path]:
    """``folder`` and the folders above it, up to ``inbox``."""
    yield folder
    if folder != inbox:
        yield from _up_to(folder.parent, inbox)
