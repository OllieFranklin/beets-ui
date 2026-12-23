"""Errors raised by the library adapter about the library: reading, migrating
or creating it. Beets' own exceptions never escape the adapter. The import's
refusals are in ``import_errors.py``.

Each error the API reports has its error code (``models/errors.py``) and its
message, which names no host path, for the API client. ``str()`` of a
library error adds the library's path, for the server log.
"""

from typing import ClassVar, final, override
lazy from collections.abc import Sequence
lazy from pathlib import Path

lazy from beets_ui.models.errors import CreationRefusal, LibraryProblem


class CodedError(Exception):
    """An error the API reports by its error code, which each concrete
    subclass sets as ``code``. A base class that leaves it to its subclasses
    says so with ``abstract=True``.

    Checked when a subclass is defined, so one without a code fails as the app
    starts, not as a bare 500 when it is first raised.
    """

    @override
    def __init_subclass__(cls, *, abstract: bool = False) -> None:
        super().__init_subclass__()
        if not abstract and not hasattr(cls, "code"):
            msg = f"{cls.__name__} sets no error code"
            raise TypeError(msg)


class LibraryError(CodedError, abstract=True):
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


class LibraryCreationRefusedError(CodedError, abstract=True):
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
