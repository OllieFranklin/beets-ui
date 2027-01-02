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

from beets_ui.library.edit_undo import EditChanges, EditedTrack, file_folder, put_back
from beets_ui.library.fields import AlbumArt, ItemId, ItemPath
from beets_ui.library.music_files import file_path
from beets_ui.library.paths import relative_report
from beets_ui.library.reasons import exception_reason
from beets_ui.library.review import tag_value
lazy from beets_ui.library.beets_db import ScopedBeetsLibrary
lazy from beets_ui.library.import_target import ImportAreas
lazy from beets_ui.models.import_requests import KeepAnswer, TagEdits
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
    unrestored: list[str] = []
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
                unrestored = put_back(changes, areas.music_dir)
                raise
    except _NotSavedError as error:
        if folder is None or not unrestored:
            return f"{error.message}. Nothing was changed."
        return (
            f"{error.message}. These files could not be put back as they were: "
            f"{', '.join(unrestored)}. Copies of them from before are in {folder.name} "
            "in the music folder."
        )
    finally:
        if folder is not None and not unrestored:
            shutil.rmtree(folder, ignore_errors=True)
    logger.info("Saved the edits to album %s", album_id)
    return None


def _save(
    answer: KeepAnswer,
    album_id: int,
    lib: ScopedBeetsLibrary,
    areas: ImportAreas,
    folder: Path,
    changes: EditChanges,
) -> None:
    """Every step but the commit, noting in ``changes`` what each changes."""
    album_edits = _values(answer.album_tags)
    with _step("The album could not be read from the library"):
        album = lib.get_album(album_id)
        if album is None:
            msg = "The album is no longer in the library"
            raise _NotSavedError(msg)
        changes.album = album
        changes.art = AlbumArt.model_validate(album).artpath
        destinations = {
            ItemId.model_validate(item).id: item.destination() for item in album.items()
        }
    with _step("The library could not be changed"):
        # Sets each on every track's row too, even one that disagreed.
        album.update(album_edits)
        album.store()
        items = list(album.items())
    for number, item in enumerate(items):
        stored = ItemPath.model_validate(item).path
        path = relative_report(stored, areas.music_dir)
        track_edits = _values(answer.tracks.get(path, {}))
        if not album_edits and not track_edits:
            continue
        item.update(track_edits)
        edits = {**album_edits, **track_edits}
        _check_dates(item, edits)
        with _step(f"{path} could not be copied, to put it back if saving fails"):
            _refuse_inbox(stored, areas)
            backup = folder / f"{number}{file_path(stored).suffix}"
            _ = shutil.copy2(os.fsdecode(stored), backup)
        changes.tracks.append(EditedTrack(item, path, stored, backup, edits))
    for track in changes.tracks:
        _write(track)
    _move(changes.tracks, album, destinations, areas)


_KEPT_TOGETHER = (
    ("albumtype", "albumtypes"),
    ("mb_artistid", "mb_artistids"),
    ("mb_albumartistid", "mb_albumartistids"),
)
"""Tags a file keeps in one place: the first is the first value of the second,
so writing one alone would be undone by the other.
"""


def _values(edits: TagEdits) -> dict[str, TagValue | None]:
    """``edits`` as they are stored: without the spaces around them, with an
    artist's multi-valued tag, which would otherwise still name the old one,
    and with both of two tags a file keeps in one place.
    """
    values = {tag: _trimmed(value) for tag, value in edits.items()}
    for artist, artists in (("artist", "artists"), ("albumartist", "albumartists")):
        name = values.get(artist)
        if isinstance(name, str) and artists not in values:
            values[artists] = [name]
    for one, many in _KEPT_TOGETHER:
        if one not in values and many not in values:
            continue
        first, all_values = values.get(one), values.get(many)
        others = all_values if isinstance(all_values, list) else []
        if isinstance(first, str) and first:
            others = [first, *(other for other in others if other != first)]
        values[many] = others
        values[one] = others[0] if others else None
    return values


def _trimmed(value: TagValue | None) -> TagValue | None:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return [text.strip() for text in value if text.strip()]
    return value


def _check_dates(item: Item, edits: dict[str, TagValue | None]) -> None:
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
        track.item.write()
        written = Item.from_path(track.current())
        kept = {tag: tag_value(written, tag) for tag in track.edits}
    for tag, value in kept.items():
        if value is None and tag_value(track.item, tag) is not None:
            msg = f"The file {track.path} can't hold the {tag} you gave"
            raise _NotSavedError(msg)
    with _step("The library could not be changed"):
        # With its time, which Beets otherwise resets when a tag changes.
        track.item.update({**kept, "mtime": track.item.current_mtime()})
        track.item.store()


def _move(
    tracks: list[EditedTrack], album: Album, destinations: dict[int, bytes], areas: ImportAreas
) -> None:
    """Move each file whose path the edits change, then the album's art, as
    ``Album.move`` does. Beets removes the folders this empties.
    """
    moved: list[EditedTrack] = []
    for track in tracks:
        with _step(f"{track.path} could not be moved"):
            destination = track.item.destination()
            if destination == destinations[ItemId.model_validate(track.item).id]:
                continue
            _refuse_inbox(destination, areas)
            track.item.move(with_album=False)
            moved.append(track)
    if moved:
        with _step("The album's art could not be moved"):
            album.move_art(item_dir=os.fsencode(file_folder(moved[0].current())))
            album.store(inherit=False)
