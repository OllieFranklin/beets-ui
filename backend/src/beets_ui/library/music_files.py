"""Deleting an album's files from the music area, safely: for the cleanup of a
half-imported album (``recovery.py``) and for removing an album in its review
(``removal.py``).
"""

import logging
import os
lazy from pathlib import Path

lazy from beets.library import Library

from beets_ui.library.fields import AlbumArt, ItemAlbum, ItemPath

logger = logging.getLogger(__name__)


def file_path(path: bytes) -> Path:
    """A path Beets stores, resolved."""
    return Path(os.fsdecode(path)).resolve()


def referenced_files(lib: Library, album_id: int | None) -> set[Path]:
    """Every file a track or the art of an album other than ``album_id`` points at."""
    referenced = {
        file_path(ItemPath.model_validate(item).path)
        for item in lib.items()
        if ItemAlbum.model_validate(item).album_id != album_id
    }
    for other in lib.albums():
        fields = AlbumArt.model_validate(other)
        if fields.id != album_id and fields.artpath:
            referenced.add(file_path(fields.artpath))
    return referenced


def safe_to_delete(path: Path, *, music: Path, inbox: Path | None, referenced: set[Path]) -> bool:
    """Whether ``path``, resolved, may be deleted: inside the music area
    ``music`` (resolved), outside the inbox, and not a file another album
    points at. Logs why not. Whether it exists is not checked.
    """
    inbox_root = None if inbox is None else inbox.resolve()
    if not path.is_relative_to(music) or path == music:
        logger.warning("Not deleting %s, which is outside the music area", path)
    elif inbox_root is not None and path.is_relative_to(inbox_root):
        logger.warning("Not deleting %s, which is in the inbox", path)
    elif path in referenced:
        logger.warning("Not deleting %s, which another album points at", path)
    else:
        return True
    return False


def may_delete(path: Path, *, music: Path, inbox: Path | None, referenced: set[Path]) -> bool:
    """Whether ``path`` is safe to delete (:func:`safe_to_delete`), and a file."""
    return safe_to_delete(path, music=music, inbox=inbox, referenced=referenced) and path.is_file()


def prune(folders: list[Path], music: Path) -> None:
    """Remove each of ``folders``, and then its parents, while they are empty,
    up to but not including the music area ``music`` (resolved).
    """
    for start in sorted(set(folders), key=lambda folder: len(folder.parts), reverse=True):
        folder = start
        while folder != music and folder.is_relative_to(music):
            try:
                folder.rmdir()
            except FileNotFoundError:
                pass
            except OSError:
                # Not empty, or not a folder.
                break
            folder = folder.parent
