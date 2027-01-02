"""Save the edits an album is kept with in its review: in the library, and in
its files, which are moved when their paths change.

As ``beet modify`` would, except that it is all or nothing. The album's rows
change in one transaction, and each file is copied first, so that when any
step fails, the rows are rolled back and the files put back as they were.
See engineering/import-review.md#editing.
"""

import logging
import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
lazy from collections.abc import Generator

from beets.library import Item
from beets.library.exceptions import FileOperationError
lazy from beets.library import Album

from beets_ui.library.edit_undo import (
    EditChanges,
    EditedArt,
    EditedTrack,
    PutBack,
    file_folder,
    put_back,
)
from beets_ui.library.edit_values import edit_values, with_pairs
from beets_ui.library.fields import AlbumArt, ItemId, ItemPath
from beets_ui.library.music_files import file_path
from beets_ui.library.paths import relative_report
from beets_ui.library.reasons import exception_reason
from beets_ui.library.review import stored_value, tag_value
lazy from beets_ui.library.beets_db import ScopedBeetsLibrary
lazy from beets_ui.library.edit_values import Values
lazy from beets_ui.library.import_target import ImportAreas
lazy from beets_ui.models.import_requests import KeepAnswer
lazy from beets_ui.models.review import TagValue

logger = logging.getLogger(__name__)


class _NotSavedError(Exception):
    """A step failed. The message names no host path."""

    def __init__(self, message: str) -> None:
        self.message: str = message
        super().__init__(message)


@contextmanager
def _step(failure: str) -> Generator[None]:
    """Run a step. Anything it raises becomes ``failure``, with the reason."""
    try:
        yield
    except _NotSavedError:
        raise
    except Exception as error:
        logger.exception("Saving a review's edits: %s", failure)
        msg = f"{failure} ({_reason(error)})"
        raise _NotSavedError(msg) from error


def _reason(error: Exception) -> str:
    """Why ``error`` happened: the ``OSError`` behind Beets' own error, if any."""
    cause: BaseException | None = error
    while cause is not None:
        found = cause.reason if isinstance(cause, FileOperationError) else cause
        if isinstance(found, OSError) and found.strerror:
            return exception_reason(found)
        cause = cause.__cause__ or cause.__context__
    return exception_reason(error)


def save_edits(
    answer: KeepAnswer, album_id: int, lib: ScopedBeetsLibrary, areas: ImportAreas
) -> str | None:
    """Save ``answer``'s edits to the album ``album_id``. Returns None once
    they are saved, or why they were not: then the album is as it was.

    The answer is checked before (``answer_checks.py``). Never raises for a
    failure.
    """
    folder: Path | None = None
    changes = EditChanges()
    left = PutBack(unrestored=[], undeleted=[])
    try:
        with lib.transaction():
            try:
                with _step("No folder for copies of its files could be made in the music folder"):
                    folder = Path(tempfile.mkdtemp(prefix=".beets-ui-edit-", dir=areas.music_dir))
                _save(answer, album_id, lib, areas, folder, changes)
                with _step("The library could not be changed"):
                    # Committed here, not as Beets' transaction ends, so that
                    # a commit that fails is undone with the rest.
                    lib.sqlite_connection().commit()
            except BaseException:
                # Beets commits a transaction even when an exception leaves it.
                lib.sqlite_connection().rollback()
                left = put_back(changes, areas.music_dir)
                raise
    except _NotSavedError as error:
        return f"{error.message}. {_outcome(left, folder)}"
    finally:
        if folder is not None and not left.unrestored:
            shutil.rmtree(folder, ignore_errors=True)
    logger.info("Saved the edits to album %s", album_id)
    return None


def _outcome(left: PutBack, folder: Path | None) -> str:
    """What a save that failed has left changed."""
    told: list[str] = []
    if folder is not None and left.unrestored:
        told.append(
            f"These files could not be put back as they were: {', '.join(left.unrestored)}. "
            f"Copies of them from before are in {folder.name} in the music folder."
        )
    if left.undeleted:
        told.append(
            "These files, made by moving the album's, could not be deleted: "
            f"{', '.join(left.undeleted)}."
        )
    return " ".join(told) or "Nothing was changed."


def _save(
    answer: KeepAnswer,
    album_id: int,
    lib: ScopedBeetsLibrary,
    areas: ImportAreas,
    folder: Path,
    changes: EditChanges,
) -> None:
    """Every step but the commit, noting in ``changes`` what each changes."""
    album_edits = edit_values(answer.album_tags)
    with _step("The album could not be read from the library"):
        album = lib.get_album(album_id)
        if album is None:
            msg = "The album is no longer in the library"
            raise _NotSavedError(msg)
        # As they are before the album's edits are set on them too.
        before = {ItemId.model_validate(item).id: item for item in album.items()}
        destinations = {number: item.destination() for number, item in before.items()}
    with _step("The library could not be changed"):
        # Sets each on every track's row too, even one that disagreed.
        album.update(with_pairs(album_edits, album))
        album.store()
        items = list(album.items())
    for number, item in enumerate(items):
        stored = ItemPath.model_validate(item).path
        path = relative_report(stored, areas.music_dir)
        edits = {**album_edits, **edit_values(answer.tracks.get(path, {}))}
        if not edits:
            continue
        edits = with_pairs(edits, before[ItemId.model_validate(item).id])
        item.update(edits)
        _check_dates(item, edits)
        with _step(f"{path} could not be copied, to put it back if saving fails"):
            _refuse_inbox(stored, areas)
            backup = folder / f"{number}{file_path(stored).suffix}"
            _ = shutil.copy2(os.fsdecode(stored), backup)
        changes.tracks.append(EditedTrack(item, path, stored, backup, edits))
    for track in changes.tracks:
        _write(track)
    _move(changes, album, destinations, areas, folder)


def _check_dates(item: Item, edits: Values) -> None:
    """Refuse a date a file cannot hold: a day without its month, or a month
    without its year. Only the library would keep it.
    """
    for prefix in ("", "original_"):
        year, month, day = (f"{prefix}{part}" for part in ("year", "month", "day"))
        if edits.keys().isdisjoint({year, month, day}):
            continue
        has_year, has_month, has_day = (
            tag_value(item, tag) is not None for tag in (year, month, day)
        )
        if (has_month and not has_year) or (has_day and not has_month):
            msg = f"A file holds {day} only with {month}, and {month} only with {year}"
            raise _NotSavedError(msg)


def _refuse_inbox(path: bytes, areas: ImportAreas) -> None:
    """Refuse to write to or move to ``path`` if a link puts it in the inbox."""
    if file_path(path).is_relative_to(areas.inbox_dir.resolve()):
        msg = "A link in the music folder leads into the inbox"
        raise _NotSavedError(msg)


def _write(track: EditedTrack) -> None:
    """Write ``track``'s tags to its file, and store its row with the edited
    tags as the file now holds them: a format may round a number, say.
    """
    with _step(f"The tags of {track.path} could not be written"):
        # None deletes a tag under every name Beets reads it from, where the
        # row's own empty value would blank only the main one.
        track.item.write(tags={tag: None for tag, value in track.edits.items() if value is None})
        written = Item.from_path(track.current())
        kept = {tag: _kept(written, tag, value) for tag, value in track.edits.items()}
    for tag, value in track.edits.items():
        if value is None and kept[tag] is not None:
            msg = f"The {tag} of {track.path} could not be cleared"
            raise _NotSavedError(msg)
        if value and not kept[tag] and not isinstance(kept[tag], float):
            msg = f"The file {track.path} can't hold the {tag} you gave"
            raise _NotSavedError(msg)
    with _step("The library could not be changed"):
        # With its time, which Beets otherwise resets when a tag changes.
        track.item.update({**kept, "mtime": track.item.current_mtime()})
        track.item.store()


def _kept(written: Item, tag: str, edit: TagValue | None) -> TagValue | None:
    """What the file holds for ``tag``, once ``edit`` is written. A 0 counts as
    a value only if one was given: a file may read as 0 for a tag it lacks.
    """
    return tag_value(written, tag) if edit is None else stored_value(written, tag)


def _move(
    changes: EditChanges,
    album: Album,
    destinations: dict[int, bytes],
    areas: ImportAreas,
    folder: Path,
) -> None:
    """Move each file whose path the edits change, then the album's art, as
    ``Album.move`` does. Beets removes the folders this empties.
    """
    moved: list[EditedTrack] = []
    for track in changes.tracks:
        with _step(f"{track.path} could not be moved"):
            destination = track.item.destination()
            if destination == destinations[ItemId.model_validate(track.item).id]:
                continue
            _refuse_inbox(destination, areas)
            track.item.move(with_album=False)
            moved.append(track)
    if moved:
        art = AlbumArt.model_validate(album).artpath
        # Beets forgets art that is missing, rather than moving it.
        if art is not None and file_path(art).exists():
            with _step("The album's art could not be copied, to put it back if saving fails"):
                backup = folder / f"art{file_path(art).suffix}"
                _ = shutil.copy2(os.fsdecode(art), backup)
            changes.art = EditedArt(album, art, backup)
        with _step("The album's art could not be moved"):
            album.move_art(item_dir=os.fsencode(file_folder(moved[0].current())))
            album.store(inherit=False)
