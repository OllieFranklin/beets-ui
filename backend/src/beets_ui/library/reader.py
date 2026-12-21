"""Open a Beets library without changing it, and read its tracks through Beets."""

from contextlib import contextmanager
from typing import Annotated, ClassVar
lazy from collections.abc import Callable, Generator, Iterable
lazy from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.errors import InvalidTrackError, LibrarySchemaMismatchError
from beets_ui.library.schema import pending_changes


class Track(BaseModel):
    """A track in the library."""

    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid", frozen=True)

    id: int
    title: str | None = Field(description="None when the track has no title.")
    artist: str | None = Field(description="None when the track has no artist.")
    album: str | None = Field(description="None when the track has no album.")
    length: float = Field(ge=0, allow_inf_nan=False, description="Duration in seconds.")


class _ItemId(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)

    id: int


class _BeetsItem(BaseModel):
    """The fields of a Beets ``Item`` that make up a track, as Beets returns them.

    Beets' loader has already normalised the stored values: NULL, a blob or
    text in a number column come back as a default or a string (see the
    trust rules in engineering/beets.md). Validation
    catches values outside the model, and any change in the types Beets returns.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True, extra="ignore", from_attributes=True
    )

    id: int
    title: str
    artist: str
    album: str
    length: Annotated[float, Field(ge=0, allow_inf_nan=False)]

    def to_track(self) -> Track:
        # Beets stores a missing text field as an empty string.
        return Track(
            id=self.id,
            title=self.title or None,
            artist=self.artist or None,
            album=self.album or None,
            length=self.length,
        )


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
        return _BeetsItem.model_validate(item).to_track()
    except ValidationError as error:
        first = error.errors()[0]
        location = first["loc"]
        field = str(location[0]) if location else None
        raise InvalidTrackError(_item_id(item), field, first["msg"]) from error


def _item_id(item: object) -> int | None:
    """The item's id, or None if the id is itself invalid."""
    try:
        return _ItemId.model_validate(item).id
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
    changes = pending_changes(path)
    if changes:
        raise LibrarySchemaMismatchError(path, changes)

    beets_library = ScopedBeetsLibrary(path, read_only=True)
    try:
        yield Library(beets_library.all_items)
    finally:
        beets_library.close()
