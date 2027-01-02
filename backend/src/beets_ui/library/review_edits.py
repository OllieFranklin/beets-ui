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
from pathlib import Path

from beets.library import Item

from beets_ui.library.edit_moves import move_files, refuse_inbox
from beets_ui.library.edit_steps import NotSavedError, failure_reason, step
from beets_ui.library.edit_undo import EditChanges, EditedTrack, PutBack, put_back
from beets_ui.library.edit_values import edit_values, with_pairs
from beets_ui.library.fields import ItemId, ItemPath
from beets_ui.library.music_files import file_path
from beets_ui.library.paths import relative_report
from beets_ui.library.review import stored_value, tag_value
lazy from beets_ui.library.beets_db import ScopedBeetsLibrary
lazy from beets_ui.library.edit_values import Values
lazy from beets_ui.library.import_target import ImportAreas
lazy from beets_ui.models.import_requests import KeepAnswer
lazy from beets_ui.models.review import TagValue

logger = logging.getLogger(__name__)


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
    committed = False
    left: PutBack | None = PutBack(unrestored=[], undeleted=[])
    try:
        with lib.transaction():
            try:
                with step("No folder for copies of its files could be made in the music folder"):
                    folder = Path(tempfile.mkdtemp(prefix=".beets-ui-edit-", dir=areas.music_dir))
                _save(answer, album_id, lib, areas, folder, changes)
                with step("The library could not be changed"):
                    # Committed here, not as Beets' transaction ends, so that
                    # a commit that fails is undone with the rest.
                    lib.sqlite_connection().commit()
                committed = True
            except BaseException:
                # Unknown until it is done, so that no copy is deleted before.
                left = None
                try:
                    lib.discard_changes()
                finally:
                    left = put_back(changes, areas.music_dir)
                raise
    except Exception as error:
        logger.exception("Saving the edits to album %s", album_id)
        if not committed:
            failure = (
                error.message
                if isinstance(error, NotSavedError)
                else f"The edits could not be saved ({failure_reason(error)})"
            )
            return f"{failure}. {_outcome(left, folder)}"
    finally:
        if folder is not None and left is not None and not left.unrestored:
            shutil.rmtree(folder, ignore_errors=True)
    logger.info("Saved the edits to album %s", album_id)
    return None


def _outcome(left: PutBack | None, folder: Path | None) -> str:
    """What a save that failed has left changed: None if that is not known."""
    told: list[str] = []
    copies = "" if folder is None else f"are in {folder.name} in the music folder."
    if left is None:
        return f"The album's files may not all be as they were. Copies of them from before {copies}"
    if left.unrestored:
        told.append(
            f"These files could not be put back as they were: {', '.join(left.unrestored)}. "
            f"Copies of them from before {copies}"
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
    with step("The album could not be read from the library"):
        album = lib.get_album(album_id)
        if album is None:
            msg = "The album is no longer in the library"
            raise NotSavedError(msg)
        # As they are before the album's edits are set on them too.
        before = {ItemId.model_validate(item).id: item for item in album.items()}
        destinations = {number: item.destination() for number, item in before.items()}
    with step("The library could not be changed"):
        # Sets each on every track's row too, even one that disagreed.
        album_values = with_pairs(album_edits, album)
        album.update(album_values)
        album.store()
        items = list(album.items())
    missing = {path for path, edits in answer.tracks.items() if edits}
    for number, item in enumerate(items):
        stored = ItemPath.model_validate(item).path
        path = relative_report(stored, areas.music_dir)
        missing.discard(path)
        edits = {**album_edits, **edit_values(answer.tracks.get(path, {}))}
        if not edits:
            continue
        edits = with_pairs(edits, before[ItemId.model_validate(item).id])
        item.update(edits)
        _check_dates(item, edits)
        with step(f"{path} could not be copied, to put it back if saving fails"):
            refuse_inbox(stored, areas)
            backup = folder / f"{number}{file_path(stored).suffix}"
            _ = shutil.copy2(os.fsdecode(stored), backup)
        changes.tracks.append(EditedTrack(item, path, stored, backup, edits))
    if missing:
        msg = f"The library no longer has these tracks: {', '.join(sorted(missing))}"
        raise NotSavedError(msg)
    written = [_write(track) for track in changes.tracks]
    if written:
        with step("The library could not be changed"):
            # As the first track's file holds them, unless it keeps others of
            # a list's values than the album.
            first = changes.tracks[0].edits
            album.update(
                {tag: written[0][tag] for tag, value in album_values.items() if first[tag] == value}
            )
            album.store(inherit=False)
    move_files(changes, album, destinations, areas, folder)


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
            raise NotSavedError(msg)


def _write(track: EditedTrack) -> Values:
    """Write ``track``'s tags to its file, and store its row with the edited
    tags as the file now holds them: a format may round a number, say. Returns
    those.
    """
    with step(f"The tags of {track.path} could not be written"):
        # None deletes a tag under every name Beets reads it from, where the
        # row's own empty value would blank only the main one.
        track.item.write(tags={tag: None for tag, value in track.edits.items() if value is None})
        written = Item.from_path(track.current())
        kept = {tag: _kept(written, tag, value) for tag, value in track.edits.items()}
    for tag, value in track.edits.items():
        if value is None and kept[tag] is not None:
            msg = f"The {tag} of {track.path} could not be cleared"
            raise NotSavedError(msg)
        if value and not kept[tag] and not isinstance(kept[tag], float):
            msg = f"The file {track.path} can't hold the {tag} you gave"
            raise NotSavedError(msg)
    with step("The library could not be changed"):
        # With its time, which Beets otherwise resets when a tag changes.
        track.item.update({**kept, "mtime": track.item.current_mtime()})
        track.item.store()
    return kept


def _kept(written: Item, tag: str, edit: TagValue | None) -> TagValue | None:
    """What the file holds for ``tag``, once ``edit`` is written. A 0 counts as
    a value only if one was given: a file may read as 0 for a tag it lacks.
    """
    return tag_value(written, tag) if edit is None else stored_value(written, tag)
