"""Remove an album an import has just saved, when its review answers remove.

As ``beet remove -d`` would for one album: its rows, its tracks' files, its
art and the folders that leaves empty in the music area. Its rows go first,
in one transaction, so the library never keeps an album whose files have
been deleted. See engineering/importing.md#the-review.
"""

import logging
import os
lazy from pathlib import Path

lazy from beets.library import Album

from beets_ui.library.fields import AlbumArt, AlbumId, ItemPath
from beets_ui.library.music_files import file_path, may_delete, prune, referenced_files
from beets_ui.library.paths import relative_report
from beets_ui.library.reasons import exception_reason
lazy from beets_ui.library.beets_db import ScopedBeetsLibrary
lazy from beets_ui.library.import_target import ImportAreas

logger = logging.getLogger(__name__)


class RemovalFailedError(Exception):
    """Removing an album in its review failed. Its rows are gone or were
    never removed, as ``message`` says, and it names the files left behind.
    The message names no host path.
    """

    def __init__(self, message: str) -> None:
        self.message: str = message
        super().__init__(message)


def remove_album(album: Album, lib: ScopedBeetsLibrary, areas: ImportAreas) -> None:
    """Remove ``album`` from ``lib``, and delete its files in the music area.

    Never deletes a file outside the music area, in the inbox, or that
    another album points at. Raises :class:`RemovalFailedError` if removing
    the rows or deleting a file fails: the rows are then all still there, or
    all gone, and the files left behind are named.
    """
    album_id = AlbumId.model_validate(album).id
    # As stored now: its art may have been set since the import loaded it.
    stored = lib.get_album(album_id)
    if stored is None:
        msg = "The album is no longer in the library"
        raise RemovalFailedError(msg)
    album = stored
    music = areas.music_dir.resolve()
    files = [file_path(ItemPath.model_validate(item).path) for item in album.items()]
    artpath = AlbumArt.model_validate(album).artpath
    if artpath:
        files.append(file_path(artpath))
    with lib.transaction():
        try:
            album.remove(delete=False, with_items=True)
        except BaseException as error:
            # Beets commits a transaction even when an exception leaves it.
            lib.sqlite_connection().rollback()
            logger.exception("Removing album %s from the library failed", album_id)
            if not isinstance(error, Exception):
                raise
            msg = f"The album could not be removed from the library: {exception_reason(error)}"
            raise RemovalFailedError(msg) from error
    referenced = referenced_files(lib, album_id)
    deleted: list[Path] = []
    left: list[Path] = []
    failure: str | None = None
    for path in files:
        if not may_delete(path, music=music, inbox=areas.inbox_dir, referenced=referenced):
            continue
        try:
            path.unlink()
        except OSError as error:
            logger.exception("Deleting %s, of a removed album, failed", path)
            failure = failure or exception_reason(error)
            left.append(path)
        else:
            deleted.append(path)
    prune([path.parent for path in [*deleted, *left]], music)
    logger.info("Removed album %s from the library, and deleted %s", album_id, deleted)
    if failure is not None:
        named = ", ".join(relative_report(os.fsencode(path), music) for path in left)
        msg = (
            f"The album was removed from the library, but deleting its files failed "
            f"({failure}). Files left in the music folder: {named}."
        )
        raise RemovalFailedError(msg)
