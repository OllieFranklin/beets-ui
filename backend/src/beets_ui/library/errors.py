"""Errors raised by the library adapter. Beets' own exceptions never escape it.

Each error the API reports has its error code (``models/errors.py``) and its
message, which names no host path, for the API client. ``str()`` of a
library error adds the library's path, for the server log.
"""

from typing import ClassVar, Literal, final
lazy from collections.abc import Sequence
lazy from pathlib import Path

lazy from beets_ui.models.errors import (
    AnswerRefusal,
    CreationRefusal,
    ImportRefusal,
    LibraryProblem,
)


class LibraryError(Exception):
    """A Beets library could not be read or migrated."""

    code: ClassVar[LibraryProblem]

    def __init__(self, path: Path, message: str) -> None:
        self.path: Path = path
        self.message: str = message
        super().__init__(f"{message} Library: {path}")


@final
class LibraryNotFoundError(LibraryError):
    """No library database exists at the given path."""

    code = "library_not_found"

    def __init__(self, path: Path) -> None:
        super().__init__(path, f"The config directory has no library database ({path.name}).")


class LibrarySchemaMismatchError(LibraryError):
    """The library cannot be opened without Beets changing it.

    It lacks tables, columns, indexes or data migrations of the pinned Beets
    version, which Beets would add or run on opening, or a newer Beets version
    wrote it. It is refused instead.
    """

    code: ClassVar[LibraryProblem] = "library_schema_mismatch"
    _summary: ClassVar[str] = "The library cannot be opened without Beets changing it"

    def __init__(self, path: Path, differences: Sequence[str]) -> None:
        self.differences: tuple[str, ...] = tuple(differences)
        super().__init__(path, f"{self._summary}: {'; '.join(self.differences)}")


@final
class LibraryNewerThanBeetsError(LibrarySchemaMismatchError):
    """A newer Beets version wrote the library: it records data migrations the
    pinned version does not know. It is neither read nor migrated.
    """

    code = "library_newer_than_beets"
    _summary = "A newer Beets version wrote the library, so it is neither read nor migrated"


@final
class LibraryMigrationUnsupportedError(LibraryError):
    """The library needs a migration that beets-ui cannot run correctly yet.

    Nothing was backed up or migrated: the library is unchanged.
    """

    code = "library_migration_unsupported"

    def __init__(self, path: Path, reasons: Sequence[str]) -> None:
        super().__init__(
            path,
            (
                "The library needs a migration that beets-ui cannot run yet, so it was not "
                f"changed: {'; '.join(reasons)}"
            ),
        )


@final
class LibraryBackupError(LibraryError):
    """The library needs migrating, but its backup could not be written.

    Nothing was migrated: the library is unchanged.
    """

    code = "library_backup_failed"

    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(
            path,
            (
                "The library needs migrating but could not be backed up, so it was not "
                f"changed: {reason}"
            ),
        )


@final
class LibraryMigrationError(LibraryError):
    """Beets failed to migrate the library, or left changes pending.

    The library may be partly migrated. ``backup`` is the copy taken before.
    """

    code = "library_migration_failed"

    def __init__(self, path: Path, backup: Path, reason: str) -> None:
        super().__init__(
            path,
            (
                f"Migrating the library failed: {reason}. The backup taken before "
                f"migrating is in the config directory: {backup.name}"
            ),
        )


@final
class LibraryCreationError(Exception):
    """A new library could not be created. Nothing was left behind.

    Not a :class:`LibraryError`: no library was there to be unavailable.
    ``reason`` names no host path.
    """

    def __init__(self, path: Path, reason: str) -> None:
        self.path: Path = path
        self.reason: str = reason
        self.message: str = f"The library could not be created: {reason}"
        super().__init__(f"{self.message} Library: {path}")


class LibraryCreationRefusedError(Exception):
    """A library was not created, to avoid one in the wrong place. Nothing was
    written. ``str()`` adds the path, for the server log.
    """

    code: ClassVar[CreationRefusal]

    def __init__(self, path: Path, message: str) -> None:
        self.path: Path = path
        self.message: str = message
        super().__init__(f"{message} Path: {path}")


@final
class LibraryExistsError(LibraryCreationRefusedError):
    """A library database already exists where a new one was to be created.
    It was left unchanged.
    """

    code = "library_exists"

    def __init__(self, path: Path) -> None:
        super().__init__(path, "The config directory already has a library database.")


@final
class MusicDirNotEmptyError(LibraryCreationRefusedError):
    """The music area holds files, so the install is not new: the config area
    may be mounted in the wrong place, and a new library would hide the real one.
    """

    code = "music_dir_not_empty"

    def __init__(self, music_dir: Path) -> None:
        super().__init__(
            music_dir,
            (
                "The music directory already holds files, so this isn't a new install: the "
                "config directory may be mounted in the wrong place."
            ),
        )


@final
class LibraryUnreadableError(LibraryError):
    """The library database exists but SQLite or Beets could not read it.

    For example, another process holds a lock on it past the timeout, it is
    corrupt, or a crashed writer left a journal that a read-only connection
    cannot roll back.
    """

    code = "library_unreadable"

    def __init__(self, path: Path, reason: str) -> None:
        self.reason: str = reason
        super().__init__(path, f"The library could not be read: {reason}")


@final
class InvalidTrackError(Exception):
    """An item Beets returned is not a valid track.

    Not a :class:`LibraryError`: the library could be read, but its data is
    not valid. ``item_id`` is None when the id itself is invalid, and
    ``field`` is None when the error is not about one field. The message
    names no host path.
    """

    def __init__(self, item_id: int | None, field: str | None, reason: str) -> None:
        self.item_id: int | None = item_id
        self.field: str | None = field
        item = "An item" if item_id is None else f"Item {item_id}"
        what = "is not a valid track" if field is None else f"has an invalid {field!r}"
        self.message: str = f"{item} {what}: {reason}"
        super().__init__(self.message)


class ImportRefusedError(Exception):
    """An import was not started. Nothing was written. The message names no
    host path.
    """

    code: ClassVar[ImportRefusal]

    def __init__(self, message: str) -> None:
        self.message: str = message
        super().__init__(message)


@final
class ImportRunningError(ImportRefusedError):
    """Another import is running. One import runs at a time."""

    code = "import_running"

    def __init__(self) -> None:
        super().__init__("Another import is running. Wait until it has finished.")


@final
class ImportCleanupPendingError(ImportRefusedError):
    """An album an earlier import left half-imported has not been cleaned up:
    its cleanup failed. A restart tries again. Imported again before that, it
    would be found as a duplicate of the broken album.
    """

    code = "cleanup_pending"

    def __init__(self) -> None:
        message = (
            "An album an earlier import left half-imported could not be cleaned up, "
            "so it would be found as a duplicate. GET /api/import says why. Restart "
            "beets-ui to try again."
        )
        super().__init__(message)


@final
class InvalidImportFolderError(ImportRefusedError):
    """The folder to import is not a folder inside the inbox, by its name:
    it is absolute, contains ``..``, or resolves outside the inbox.
    """

    code = "invalid_folder"

    def __init__(self, problem: Literal["absolute", "parent", "outside"]) -> None:
        match problem:
            case "absolute":
                reason = "it is an absolute path"
            case "parent":
                reason = "it contains '..'"
            case "outside":
                reason = "it resolves to a folder outside the inbox"
        super().__init__(f"The folder must be inside the inbox, given relative to it: {reason}.")


@final
class ImportFolderNotFoundError(ImportRefusedError):
    """The inbox has no folder by that name."""

    code = "folder_not_found"

    def __init__(self, folder: str) -> None:
        super().__init__(f"The inbox has no folder {folder!r}.")


class ImportAnswerRefusedError(Exception):
    """An answer to an import's question was refused. The import is unchanged:
    whatever was waiting still waits.
    """

    code: ClassVar[AnswerRefusal]

    def __init__(self, message: str) -> None:
        self.message: str = message
        super().__init__(message)


@final
class NotWaitingError(ImportAnswerRefusedError):
    """No import is waiting for an answer."""

    code = "not_waiting"

    def __init__(self) -> None:
        super().__init__("No import is waiting for an answer.")


@final
class AlbumNotCurrentError(ImportAnswerRefusedError):
    """The answer is for an album other than the one waiting."""

    code = "album_not_current"

    def __init__(self, album: int, current: int) -> None:
        super().__init__(f"Album {album} is not waiting for an answer; album {current} is.")


@final
class CandidateNotFoundError(ImportAnswerRefusedError):
    """The waiting album has no candidate with that index."""

    code = "candidate_not_found"

    def __init__(self, candidate: int, count: int) -> None:
        super().__init__(f"The album has no candidate {candidate}; it has {count}.")
