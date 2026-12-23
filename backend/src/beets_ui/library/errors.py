"""Errors raised by the library adapter. Beets' own exceptions never escape it."""

lazy from collections.abc import Sequence
lazy from pathlib import Path


class LibraryError(Exception):
    """A Beets library could not be read or migrated."""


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


class LibraryNewerThanBeetsError(LibrarySchemaMismatchError):
    """A newer Beets version wrote the library: it records data migrations the
    pinned version does not know. It is neither read nor migrated.
    """


class LibraryMigrationUnsupportedError(LibraryError):
    """The library needs a migration that beets-ui cannot run correctly yet.

    Nothing was backed up or migrated: the library is unchanged.
    """

    def __init__(self, path: Path, reasons: Sequence[str]) -> None:
        self.path: Path = path
        self.reasons: tuple[str, ...] = tuple(reasons)
        super().__init__(
            f"The library at {path} needs a migration beets-ui cannot run yet: "
            + "; ".join(self.reasons)
        )


class LibraryBackupError(LibraryError):
    """The library needs migrating, but its backup could not be written.

    Nothing was migrated: the library is unchanged.
    """

    def __init__(self, path: Path, reason: str) -> None:
        self.path: Path = path
        self.reason: str = reason
        super().__init__(f"The library at {path} could not be backed up: {reason}")


class LibraryMigrationError(LibraryError):
    """Beets failed to migrate the library, or left changes pending.

    The library may be partly migrated. ``backup`` is the copy taken before.
    """

    def __init__(self, path: Path, backup: Path, reason: str) -> None:
        self.path: Path = path
        self.backup: Path = backup
        self.reason: str = reason
        super().__init__(
            f"Migrating the library at {path} failed: {reason}. It was backed up to {backup}"
        )


class LibraryExistsError(LibraryError):
    """A library database already exists where a new one was to be created.
    It was left unchanged.
    """

    def __init__(self, path: Path) -> None:
        self.path: Path = path
        super().__init__(f"A library database already exists at {path}")


class LibraryCreationError(LibraryError):
    """A new library could not be created. Nothing was left behind."""

    def __init__(self, path: Path, reason: str) -> None:
        self.path: Path = path
        self.reason: str = reason
        super().__init__(f"A library could not be created at {path}: {reason}")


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


class ImportRefusedError(Exception):
    """An import was not started. Nothing was written."""


class ImportRunningError(ImportRefusedError):
    """Another import is running. One import runs at a time."""

    def __init__(self) -> None:
        super().__init__("Another import is running")


class ImportCleanupPendingError(ImportRefusedError):
    """An album an earlier import left half-imported has not been cleaned up:
    its cleanup failed. A restart tries again. Imported again before that, it
    would be found as a duplicate of the broken album.
    """

    def __init__(self) -> None:
        super().__init__("A half-imported album has not been cleaned up")


class InvalidImportFolderError(ImportRefusedError):
    """The folder to import is not a folder inside the inbox, by its name:
    it is absolute, contains ``..``, or resolves outside the inbox.
    """

    def __init__(self, folder: str, reason: str) -> None:
        self.folder: str = folder
        self.reason: str = reason
        super().__init__(f"Cannot import {folder!r}: {reason}")


class ImportFolderNotFoundError(ImportRefusedError):
    """The inbox has no folder by that name."""

    def __init__(self, folder: str) -> None:
        self.folder: str = folder
        super().__init__(f"The inbox has no folder {folder!r}")


class ImportAnswerRefusedError(Exception):
    """An answer to an import's question was refused. The import is unchanged:
    whatever was waiting still waits.
    """


class NotWaitingError(ImportAnswerRefusedError):
    """No import is waiting for an answer."""

    def __init__(self) -> None:
        super().__init__("No import is waiting for an answer")


class AlbumNotCurrentError(ImportAnswerRefusedError):
    """The answer is for an album other than the one waiting."""

    def __init__(self, album: int, current: int) -> None:
        self.album: int = album
        self.current: int = current
        super().__init__(f"Album {album} is not the one waiting; album {current} is")


class CandidateNotFoundError(ImportAnswerRefusedError):
    """The waiting album has no candidate with that index."""

    def __init__(self, candidate: int, count: int) -> None:
        self.candidate: int = candidate
        self.count: int = count
        super().__init__(f"The album has no candidate {candidate}; it has {count}")
