"""Moving an album's files and art when a review's edits change their paths
(``review_edits.py``).
"""

import os
import shutil
lazy from pathlib import Path

from beets.util import samefile, unique_path
lazy from beets.library import Album

from beets_ui.library.edit_steps import NotSavedError, step
from beets_ui.library.edit_undo import EditChanges, EditedArt, EditedTrack, file_folder
from beets_ui.library.fields import AlbumArt, ItemId
from beets_ui.library.music_files import file_path
lazy from beets_ui.library.import_target import ImportAreas


def refuse_inbox(path: bytes, areas: ImportAreas) -> None:
    """Refuse to write to or move to ``path`` if a link puts it in the inbox."""
    if file_path(path).is_relative_to(areas.inbox_dir.resolve()):
        msg = "A link in the music folder leads into the inbox"
        raise NotSavedError(msg)


def move_files(
    changes: EditChanges,
    album: Album,
    destinations: dict[int, bytes],
    areas: ImportAreas,
    folder: Path,
) -> None:
    """Move each file whose path the edits change from ``destinations``, then
    the album's art, as ``Album.move`` does. Beets removes the folders this
    empties. ``changes`` notes each place a file may be before it is moved there.
    """
    moved = [
        track
        for track in changes.tracks
        if _destination(track) != destinations[ItemId.model_validate(track.item).id]
    ]
    for track in moved:
        _move_track(track, areas)
    for track in moved:
        # Another track had its name until all had moved, as when two swap.
        if track.current() != (wanted := _destination(track)) and not file_path(wanted).exists():
            _move_track(track, areas)
    if moved:
        _move_art(changes, album, file_folder(moved[0].current()), folder)


def _destination(track: EditedTrack) -> bytes:
    with step(f"{track.path} could not be moved"):
        return track.item.destination()


def _move_track(track: EditedTrack, areas: ImportAreas) -> None:
    with step(f"{track.path} could not be moved"):
        destination = track.item.destination()
        refuse_inbox(destination, areas)
        track.places.append(_free_place(track.current(), destination))
        track.item.move(with_album=False)


def _free_place(source: bytes, destination: bytes) -> bytes:
    """Where Beets moves ``source``: to ``destination``, or a name beside it
    that no file has.
    """
    return destination if samefile(source, destination) else unique_path(destination)


def _move_art(changes: EditChanges, album: Album, to: Path, folder: Path) -> None:
    stored = AlbumArt.model_validate(album).artpath
    # Beets forgets art that is missing, rather than moving it.
    if stored is not None and file_path(stored).exists():
        with step("The album's art could not be copied, to put it back if saving fails"):
            backup = folder / f"art{file_path(stored).suffix}"
            _ = shutil.copy2(os.fsdecode(stored), backup)
        with step("The album's art could not be moved"):
            destination = album.art_destination(stored, item_dir=os.fsencode(to))
            if destination != stored:
                changes.art = EditedArt(stored, backup, [_free_place(stored, destination)])
    with step("The album's art could not be moved"):
        album.move_art(item_dir=os.fsencode(to))
        album.store(inherit=False)
