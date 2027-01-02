"""Remove an album an import has just saved, when its review answers remove.

As ``beet remove -d`` would for one album: its rows, its tracks' files, its
art and the folders that leaves empty in the music area. Its rows go first,
in one transaction, so the library never keeps an album whose files have
been deleted. See engineering/import-review.md.
"""

import logging
lazy from pathlib import Path

lazy from beets.library import Album

from beets_ui.library.fields import AlbumArt, AlbumId, ItemPath
from beets_ui.library.music_files import (
    KeptReason,
    file_path,
    prune,
    reason_to_keep,
    referenced_files,
)
from beets_ui.library.paths import relative_report
from beets_ui.library.reasons import ExplainedError, exception_reason
lazy from beets_ui.library.beets_db import ScopedBeetsLibrary
lazy from beets_ui.library.import_target import ImportAreas

logger = logging.getLogger(__name__)


class RemovalFailedError(ExplainedError):
    """Removing an album in its review failed. The message says whether its
    rows were removed, and names the files left behind.
    """


def remove_album(album: Album, lib: ScopedBeetsLibrary, areas: ImportAreas) -> None:
    """Remove ``album`` from ``lib``, and delete its files in the music area.

    Never deletes a file outside the music area, in the inbox, or that
    another album points at. Raises :class:`RemovalFailedError` if reading
    what to delete, removing the rows or deleting a file fails: the rows are
    then all still there, or all gone, and the files left behind are named.
    """
    album_id = AlbumId.model_validate(album).id
    music = areas.music_dir.resolve()
    try:
        # As stored now: its art may have been set since the import loaded it.
        album = _stored(lib, album_id)
        # As Beets stores them, which is how a file left behind is named.
        files = [ItemPath.model_validate(item).path for item in album.items()]
        artpath = AlbumArt.model_validate(album).artpath
        if artpath:
            files.append(artpath)
        # Before anything changes: a library it cannot read fails the removal here.
        referenced = referenced_files(lib, album_id)
    except RemovalFailedError:
        raise
    except Exception as error:
        logger.exception("Preparing to remove album %s failed", album_id)
        msg = f"The album could not be removed, and nothing was changed: {exception_reason(error)}"
        raise RemovalFailedError(msg) from error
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
    _delete(files, music=music, areas=areas, referenced=referenced)
    logger.info("Removed album %s from the library", album_id)


def _stored(lib: ScopedBeetsLibrary, album_id: int) -> Album:
    stored = lib.get_album(album_id)
    if stored is None:
        msg = "The album is no longer in the library, so there was nothing to remove"
        raise RemovalFailedError(msg)
    return stored


_KEPT_BECAUSE: dict[KeptReason, str] = {
    "outside_music": "a file is outside the music folder, through a link",
    "in_inbox": "a file is in the inbox",
    "referenced": "another album points at a file",
}


def _delete(files: list[bytes], *, music: Path, areas: ImportAreas, referenced: set[Path]) -> None:
    """Delete the removed album's ``files``, as Beets stores them, and prune
    the folders left empty. A file that is really missing, or that another
    album points at, is skipped. Any other file not deleted, whether it
    could not be or must not be, is named as left behind.
    """
    deleted: list[Path] = []
    left: list[bytes] = []
    reasons: list[str] = []
    for stored in files:
        path = file_path(stored)
        kept = reason_to_keep(path, music=music, inbox=areas.inbox_dir, referenced=referenced)
        if kept == "referenced":
            continue
        if kept is not None:
            reasons.append(_KEPT_BECAUSE[kept])
            left.append(stored)
            continue
        try:
            path.unlink()
        except FileNotFoundError:
            continue
        except OSError as error:
            logger.exception("Deleting %s, of a removed album, failed", path)
            reasons.append(exception_reason(error))
            left.append(stored)
        else:
            deleted.append(path)
    prune([path.parent for path in deleted], music)
    logger.info("Deleted the removed album's files %s", deleted)
    if left:
        why = "; ".join(dict.fromkeys(reasons))
        named = ", ".join(_named(stored, areas.music_dir) for stored in left)
        msg = (
            f"The album was removed from the library, but not all its files were deleted "
            f"({why}). Files left in the music folder: {named}."
        )
        raise RemovalFailedError(msg)


def _named(stored: bytes, music_dir: Path) -> str:
    """A file left behind, relative to the music area, never as a host path."""
    try:
        return relative_report(stored, music_dir)
    except ValueError:
        return "a file outside the music folder"
