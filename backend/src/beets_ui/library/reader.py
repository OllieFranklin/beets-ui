"""Open a Beets library without changing it, and read its tracks through Beets."""

from contextlib import contextmanager
lazy from collections.abc import Callable, Generator, Iterable
lazy from pathlib import Path

from pydantic import ValidationError

from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.errors import InvalidTrackError
from beets_ui.library.fields import ItemId, TrackFields
from beets_ui.library.schema import require_current
from beets_ui.models.tracks import Track


class Library:
    """An open Beets library. Obtain one from :func:`open_library`."""

    def __init__(self, items: Callable[[], Iterable[object]]) -> None:
        self._items: Callable[[], Iterable[object]] = items

    def tracks(self) -> list[Track]:
        """Every track in the library, ordered by id.

        Read through Beets' ``Item`` API. Raises :class:`InvalidTrackError` for
        the first item that is not a valid track; no partial data is returned.
        """
        tracks = [_to_track(item) for item in self._items()]
        return sorted(tracks, key=lambda track: track.id)


def _to_track(item: object) -> Track:
    try:
        fields = TrackFields.model_validate(item)
    except ValidationError as error:
        first = error.errors()[0]
        location = first["loc"]
        field = str(location[0]) if location else None
        raise InvalidTrackError(_item_id(item), field, first["msg"]) from error
    # Beets stores a missing text field as an empty string.
    return Track(
        id=fields.id,
        title=fields.title or None,
        artist=fields.artist or None,
        album=fields.album or None,
        length=fields.length,
    )


def _item_id(item: object) -> int | None:
    """The item's id, or None if the id is itself invalid."""
    try:
        return ItemId.model_validate(item).id
    except ValidationError:
        return None


@contextmanager
def open_library(path: Path) -> Generator[Library]:
    """Open the Beets library database at ``path`` for reading.

    The file is never modified or created. Raises
    :class:`LibraryNotFoundError` if it does not exist, and
    :class:`LibrarySchemaMismatchError` if Beets would change it on opening
    (it lacks tables, columns, indexes or data migrations of the pinned Beets
    version), :class:`LibraryNewerThanBeetsError` (a subclass) if a newer Beets
    version wrote it, and
    :class:`LibraryUnreadableError` for any other database error.
    """
    # Checked before Beets sees the file, so Beets' schema setup and data
    # migrations never start.
    require_current(path)

    beets_library = ScopedBeetsLibrary(path, mode="ro")
    try:
        yield Library(beets_library.all_items)
    finally:
        beets_library.close()
