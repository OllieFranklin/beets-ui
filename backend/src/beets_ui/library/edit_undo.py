"""What saving a review's edits has changed so far, and putting it back when
saving fails: each file as it was, where it was (``review_edits.py``).
"""

import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

lazy from beets.library import Album, Item

from beets_ui.library.fields import AlbumArt, ItemPath
from beets_ui.library.music_files import prune
from beets_ui.library.paths import relative_report
lazy from beets_ui.models.review import TagValue

logger = logging.getLogger(__name__)


@dataclass
class EditedTrack:
    """A track being changed."""

    item: Item
    path: str
    """Its copy's path before the edits, as the review reports it."""
    stored: bytes
    """That path, as Beets stores it."""
    backup: Path
    """A copy of the file as it was."""
    edits: dict[str, TagValue | None]
    """Every tag to set on it, the album's included."""

    def current(self) -> bytes:
        """Where its file is now."""
        return ItemPath.model_validate(self.item).path


@dataclass
class EditChanges:
    """What a save has changed so far, to undo if it fails."""

    tracks: list[EditedTrack] = field(default_factory=list[EditedTrack])
    album: Album | None = None
    art: bytes | None = None
    """The album's art file before the edits."""


def file_folder(path: bytes) -> Path:
    return Path(os.fsdecode(path)).parent


def put_back(changes: EditChanges, music_dir: Path) -> list[str]:
    """Undo ``changes``: put each file back as it was, where it was, and remove
    the folders that leaves empty. Returns the files it could not put back.
    """
    moved = [track for track in changes.tracks if track.current() != track.stored]
    failed: list[str] = []
    # All of them first: one may have moved to where another was.
    for track in moved:
        try:
            Path(os.fsdecode(track.current())).unlink(missing_ok=True)
        except OSError:
            logger.exception("Deleting the moved %r failed", track.current())
            failed.append(track.path)
    for track in changes.tracks:
        if not _restore(track.backup, track.stored) and track.path not in failed:
            failed.append(track.path)
    emptied = [file_folder(track.current()) for track in moved]
    art = None if changes.album is None else AlbumArt.model_validate(changes.album).artpath
    if art is not None and changes.art is not None and art != changes.art:
        if not _restore(Path(os.fsdecode(art)), changes.art):
            failed.append(relative_report(changes.art, music_dir))
        emptied.append(file_folder(art))
    prune([folder.resolve() for folder in emptied], music_dir.resolve())
    return failed


def _restore(source: Path, stored: bytes) -> bool:
    """Move ``source`` to the path ``stored``, replacing what is there."""
    target = Path(os.fsdecode(stored))
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _ = shutil.move(source, target)
    except OSError:
        logger.exception("Putting %s back failed", target)
        return False
    return True
