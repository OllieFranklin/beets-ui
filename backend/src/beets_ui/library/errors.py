"""Errors raised by the library adapter. Beets' own exceptions never escape it."""

lazy from collections.abc import Sequence
lazy from pathlib import Path


class LibraryError(Exception):
    """A Beets library could not be read."""


class LibraryNotFoundError(LibraryError):
    """No library database exists at the given path."""

    def __init__(self, path: Path) -> None:
        self.path: Path = path
        super().__init__(f"No Beets library database at {path}")


class LibrarySchemaMismatchError(LibraryError):
    """The library cannot be opened without Beets changing it.

    It lacks tables, columns, indexes or data migrations of the pinned Beets
    version, which Beets would add or run on opening, or a newer Beets version
    wrote it. It is refused instead.
    """

    def __init__(self, path: Path, differences: Sequence[str]) -> None:
        self.path: Path = path
        self.differences: tuple[str, ...] = tuple(differences)
        super().__init__(
            f"The library at {path} cannot be opened without Beets changing it: "
            + "; ".join(self.differences)
        )


class LibraryUnreadableError(LibraryError):
    """The library database exists but SQLite or Beets could not read it.

    For example, another process holds a lock on it past the timeout, it is
    corrupt, or a crashed writer left a journal that a read-only connection
    cannot roll back.
    """

    def __init__(self, path: Path, reason: str) -> None:
        self.path: Path = path
        self.reason: str = reason
        super().__init__(f"The library at {path} could not be read: {reason}")


class InvalidTrackError(LibraryError):
    """An item Beets returned is not a valid track.

    ``item_id`` is None when the id itself is invalid, and ``field`` is None
    when the error is not about one field.
    """

    def __init__(self, item_id: int | None, field: str | None, reason: str) -> None:
        self.item_id: int | None = item_id
        self.field: str | None = field
        self.reason: str = reason
        item = "An item" if item_id is None else f"Item {item_id}"
        what = "is not a valid track" if field is None else f"has an invalid {field!r}"
        super().__init__(f"{item} {what}: {reason}")
