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


class InvalidTrackError(LibraryError):
    """A stored item has a value that is not a valid track field."""

    def __init__(self, item_id: int, field: str, reason: str) -> None:
        self.item_id: int = item_id
        self.field: str = field
        self.reason: str = reason
        super().__init__(f"Item {item_id} has an invalid {field!r}: {reason}")
