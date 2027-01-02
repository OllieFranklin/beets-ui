"""What saving a review's edits has changed so far, and putting it back when
saving fails: each file as it was, where it was (``review_edits.py``).
"""

import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

lazy from beets.library import Item

from beets_ui.library.fields import ItemPath
from beets_ui.library.music_files import prune
from beets_ui.library.paths import relative_report
lazy from beets_ui.library.edit_values import Values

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
    edits: Values
    """Every tag to set on it, the album's included."""
    places: list[bytes] = field(default_factory=list[bytes])
    """Each place it may have been moved to. None held a file when it was noted."""

    def current(self) -> bytes:
        """Where its file is now."""
        return ItemPath.model_validate(self.item).path


@dataclass
class EditedArt:
    """An album's art file being moved."""

    stored: bytes
    """Its path before the edits, as Beets stores it."""
    backup: Path
    """A copy of the file."""
    places: list[bytes]
    """Each place it may have been moved to. None held a file when it was noted."""


@dataclass
class EditChanges:
    """What a save has changed so far, to undo if it fails."""

    tracks: list[EditedTrack] = field(default_factory=list[EditedTrack])
    art: EditedArt | None = None


@dataclass(frozen=True)
class PutBack:
    """What putting everything back could not do, as paths in the music area."""

    unrestored: list[str]
    """Files that are not as they were. Each one's copy is still in its folder."""
    undeleted: list[str]
    """Moved files left where the edits put them."""


def file_folder(path: bytes) -> Path:
    return Path(os.fsdecode(path)).parent


def put_back(changes: EditChanges, music_dir: Path) -> PutBack:
    """Undo ``changes``: put each file back as it was, where it was, and remove
    the folders that leaves empty.
    """
    changed: list[EditedTrack | EditedArt] = [*changes.tracks]
    # Art that was not moved is as it was: only tracks are written to.
    if (art := changes.art) is not None and (
        not _exists(art.stored) or any(_exists(place) for place in art.places)
    ):
        changed.append(art)
    # Not where the library says each is: a move can fail after the file has
    # moved, and before its row says so.
    moved = [place for file in changed for place in file.places]
    # All of them first: one may have moved to where another was.
    undeleted = {path for path in moved if not _delete(path)}
    restored = {file.stored for file in changed if _restore(file.backup, file.stored)}
    prune([file_folder(path).resolve() for path in moved], music_dir.resolve())
    return PutBack(
        unrestored=[
            relative_report(file.stored, music_dir)
            for file in changed
            if file.stored not in restored
        ],
        undeleted=[
            relative_report(path, music_dir)
            for path in moved
            if path in undeleted and path not in restored
        ],
    )


def _exists(path: bytes) -> bool:
    return Path(os.fsdecode(path)).exists()


def _delete(path: bytes) -> bool:
    try:
        Path(os.fsdecode(path)).unlink(missing_ok=True)
    except OSError:
        logger.exception("Deleting the moved %r failed", path)
        return False
    return True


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
