"""Bring an existing library up to the pinned Beets version, after a backup.

The only code that lets Beets change an existing library's schema. Reading
(``reader.py``) never does. See ``engineering/beets.md``.
"""

import sqlite3
from contextlib import closing, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
lazy from pathlib import Path

from beets_ui.library.beets_db import BEETS_VERSION, ScopedBeetsLibrary
from beets_ui.library.errors import (
    LibraryBackupError,
    LibraryError,
    LibraryMigrationError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)
from beets_ui.library.schema import pending_changes


@dataclass(frozen=True)
class Migrated:
    """A library that was migrated."""

    changes: tuple[str, ...]
    """What Beets changed, as reported before migrating."""
    backup: Path
    """The copy of the database taken before any change."""


def migrate_library(path: Path) -> Migrated | None:
    """Let the pinned Beets version bring the library at ``path`` up to date.

    Returns None, without writing anything, if the library is already current.
    Otherwise a consistent copy of the database is first written next to it,
    named with the time and the Beets version, and then Beets opens the
    library for writing, which creates missing tables, columns and indexes and
    runs unrecorded data migrations.

    Raises :class:`LibraryBackupError` if the backup could not be written (the
    library is then unchanged) and :class:`LibraryMigrationError` if Beets
    failed or left changes pending (the backup is kept). Raises the errors of
    :func:`~beets_ui.library.schema.pending_changes` unchanged, so a library a
    newer Beets wrote is never touched.
    """
    changes = pending_changes(path)
    if not changes:
        return None
    backup = _backup(path)
    try:
        ScopedBeetsLibrary(path, read_only=False).close()
        remaining = pending_changes(path)
    except LibraryError as error:
        raise LibraryMigrationError(path, backup, _library_reason(error)) from error
    except Exception as error:
        # Beets' migration code is not beets-ui's, and may raise anything. A
        # failure must leave the app running and be reported, not crash it.
        # Only the type is reported: the message may name a host path. The
        # full exception is chained, for the server log.
        raise LibraryMigrationError(path, backup, type(error).__name__) from error
    if remaining:
        raise LibraryMigrationError(path, backup, "Beets left " + "; ".join(remaining))
    return Migrated(changes=tuple(changes), backup=backup)


def _backup_name(database: Path, now: datetime) -> str:
    """The backup file's name, such as ``library.db.2026-12-21T120000Z.before-beets-2.15.0.bak``."""
    return f"{database.name}.{now:%Y-%m-%dT%H%M%SZ}.before-beets-{BEETS_VERSION}.bak"


def _backup(path: Path) -> Path:
    """Copy the database at ``path`` next to it, with SQLite's backup API.

    The copy is consistent even if the database has a journal. The backup
    file is created exclusively, so an existing file is never overwritten;
    a partial copy is removed.
    """
    destination = path.with_name(_backup_name(path, datetime.now(UTC)))
    try:
        destination.touch(exist_ok=False)
    except OSError as error:
        raise LibraryBackupError(path, _os_reason(error)) from error
    source_uri = f"{path.absolute().as_uri()}?mode=ro"
    try:
        with (
            closing(sqlite3.connect(source_uri, uri=True)) as source,
            closing(sqlite3.connect(destination)) as target,
        ):
            source.backup(target)
    except sqlite3.Error as error:
        _remove_partial(destination)
        raise LibraryBackupError(path, str(error)) from error
    except OSError as error:
        _remove_partial(destination)
        raise LibraryBackupError(path, _os_reason(error)) from error
    return destination


def _remove_partial(backup: Path) -> None:
    """Remove a partial backup. If that fails too, it is left: never worse
    than the backup error being reported.
    """
    with suppress(OSError):
        backup.unlink(missing_ok=True)


def _library_reason(error: LibraryError) -> str:
    """The reason for ``error``, without the path it names."""
    match error:
        case LibraryUnreadableError():
            return error.reason
        case LibrarySchemaMismatchError():
            return "; ".join(error.differences)
        case _:
            return type(error).__name__


def _os_reason(error: OSError) -> str:
    """The reason for ``error``, without the path it names."""
    return error.strerror or type(error).__name__
