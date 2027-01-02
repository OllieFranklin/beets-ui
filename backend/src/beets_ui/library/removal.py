"""Remove an album an import has just saved, when its review answers remove.

As ``beet remove -d`` would for one album: its rows, its tracks' files, its
art and the folders that leaves empty in the music area. Its rows go first,
in one transaction, so the library never keeps an album whose files have
been deleted. See engineering/import-review.md.
"""

import logging
from dataclasses import dataclass
from typing import Literal
lazy from pathlib import Path

lazy from beets.library import Album

from beets_ui.library.fields import AlbumArt, AlbumId, ItemPath
from beets_ui.library.music_files import file_path, prune, reason_to_keep, referenced_files
from beets_ui.library.paths import relative_report
from beets_ui.library.reasons import exception_reason
from beets_ui.models.import_results import FailedAlbum, LeftFile, LeftReason
lazy from beets_ui.library.beets_db import ScopedBeetsLibrary
lazy from beets_ui.library.import_target import ImportAreas

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Removal:
    """What became of an album removed in its review."""

    failure: str | None
    """Why the removal failed, for the import to report; None if it did not."""
    gone: bool
    """Whether the album had already left the library, so nothing was deleted."""
    in_library: bool
    """Whether the album is still in the library: then nothing was deleted."""
    files_left: list[LeftFile]
    """Its files left in the music area once its rows were removed."""

    def failed(self, saved: FailedAlbum) -> FailedAlbum:
        """``saved``, the result of the album as saved, once this removal of
        it has failed.
        """
        return saved.model_copy(
            update={
                "failure": "album_gone" if self.gone else "removal_failed",
                "in_library": self.in_library,
                "album_id": saved.album_id if self.in_library else None,
                "files_left": self.files_left,
            }
        )


type _Outcome = Literal["deleted", "missing", "shared"] | LeftFile
"""What became of one of the album's files: deleted, already missing,
another album's too (so kept), or left behind, and why.
"""


def remove_album(album: Album, lib: ScopedBeetsLibrary, areas: ImportAreas) -> Removal:
    """Remove ``album`` from ``lib``, and delete its files in the music area.

    Never deletes a file outside the music area, in the inbox, or that
    another album points at. Never raises for a failure: the result says
    whether the album's rows are all still there or all gone, and which of
    its files are left behind.
    """
    album_id = AlbumId.model_validate(album).id
    try:
        # As stored now: its art may have been set since the import loaded it.
        stored = lib.get_album(album_id)
        if stored is None:
            return Removal(
                failure=(
                    "The album had already left the library, so none of its files were "
                    "deleted. They may still be in the music folder."
                ),
                in_library=False,
                gone=True,
                files_left=[],
            )
        # As Beets stores them, which is how a file left behind is named.
        files = [ItemPath.model_validate(item).path for item in stored.items()]
        artpath = AlbumArt.model_validate(stored).artpath
        if artpath:
            files.append(artpath)
        # Before anything changes: a library it cannot read fails the removal here.
        referenced = referenced_files(lib, album_id)
    except Exception as error:
        logger.exception("Preparing to remove album %s failed", album_id)
        return _kept(f"The album could not be removed: {exception_reason(error)}")
    with lib.transaction():
        try:
            stored.remove(delete=False, with_items=True)
            # Committed here, not as Beets' transaction ends, so that a
            # commit that fails is rolled back, and Beets' own commit then
            # has nothing to do and releases its lock.
            lib.sqlite_connection().commit()
        except BaseException as error:
            # Beets commits a transaction even when an exception leaves it.
            lib.sqlite_connection().rollback()
            logger.exception("Removing album %s from the library failed", album_id)
            if not isinstance(error, Exception):
                raise
            return _kept(
                f"The album could not be removed from the library: {exception_reason(error)}"
            )
    left = _delete(files, areas=areas, referenced=referenced)
    logger.info("Removed album %s from the library", album_id)
    if not left:
        return Removal(failure=None, in_library=False, gone=False, files_left=[])
    why = "; ".join(dict.fromkeys(file.error or _LEFT_BECAUSE[file.reason] for file in left))
    named = ", ".join(file.path or "one outside the music folder" for file in left)
    msg = (
        f"The album was removed from the library, but not all its files were deleted "
        f"({why}). Files left in the music folder: {named}."
    )
    return Removal(failure=msg, in_library=False, gone=False, files_left=left)


def _kept(failure: str) -> Removal:
    """A removal that changed nothing: the album is still in the library."""
    return Removal(
        failure=f"{failure}. Nothing was changed.", in_library=True, gone=False, files_left=[]
    )


_LEFT_BECAUSE: dict[LeftReason, str] = {
    "outside_music": "a file is outside the music folder, through a link",
    "in_inbox": "a file is in the inbox",
    "not_deleted": "a file could not be deleted",
}


def _delete(files: list[bytes], *, areas: ImportAreas, referenced: set[Path]) -> list[LeftFile]:
    """Delete the removed album's ``files``, as Beets stores them, prune the
    folders left empty, and return the files left behind.
    """
    music = areas.music_dir.resolve()
    outcomes = [
        (stored, _delete_one(stored, music=music, areas=areas, referenced=referenced))
        for stored in files
    ]
    deleted = [file_path(stored) for stored, outcome in outcomes if outcome == "deleted"]
    try:
        prune([path.parent for path in deleted], music)
    except Exception:
        # Only empty folders are left behind: nothing to report.
        logger.exception("Pruning the removed album's folders failed")
    logger.info("Deleted the removed album's files %s", deleted)
    return [outcome for _, outcome in outcomes if isinstance(outcome, LeftFile)]


def _delete_one(
    stored: bytes, *, music: Path, areas: ImportAreas, referenced: set[Path]
) -> _Outcome:
    try:
        path = file_path(stored)
        kept = reason_to_keep(path, music=music, inbox=areas.inbox_dir, referenced=referenced)
        match kept:
            case "referenced":
                return "shared"
            case "outside_music" | "in_inbox":
                return _left(stored, areas, kept, None)
            case None:
                path.unlink()
                return "deleted"
    except FileNotFoundError:
        return "missing"
    except Exception as error:
        logger.exception("Deleting %r, of a removed album, failed", stored)
        return _left(stored, areas, "not_deleted", exception_reason(error))


def _left(stored: bytes, areas: ImportAreas, reason: LeftReason, error: str | None) -> LeftFile:
    """A file left behind, relative to the music area, never as a host path."""
    try:
        path = relative_report(stored, areas.music_dir)
    except ValueError:
        path = None
    return LeftFile(path=path, reason=reason, error=error)
