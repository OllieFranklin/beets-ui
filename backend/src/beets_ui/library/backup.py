"""Backups of the library database, taken before beets-ui changes it at startup.

Migrating the library (``migration.py``) and cleaning up a half-imported album
(``recovery.py``) each take one first. See engineering/beets.md.
"""

import sqlite3
from contextlib import closing, suppress
from datetime import UTC, datetime
lazy from pathlib import Path

from beets_ui.library.errors import LibraryBackupError


def backup_name(database: Path, now: datetime, purpose: str) -> str:
    """The backup file's name, such as
    ``library.db.2026-12-21T120000Z.before-beets-2.15.0.bak``.
    """
    return f"{database.name}.{now:%Y-%m-%dT%H%M%SZ}.{purpose}.bak"


def backup_library(path: Path, purpose: str) -> Path:
    """Copy the database at ``path`` next to it, with SQLite's backup API, and
    return the copy's path. ``purpose`` names it, such as ``before-import-cleanup``.

    The copy is consistent even if the database has a journal. The backup
    file is created exclusively, so an existing file is never overwritten;
    a partial copy is removed. Raises :class:`LibraryBackupError`.
    """
    destination = path.with_name(backup_name(path, datetime.now(UTC), purpose))
    try:
        destination.touch(exist_ok=False)
    except OSError as error:
        raise LibraryBackupError(path, os_reason(error)) from error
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
        raise LibraryBackupError(path, os_reason(error)) from error
    return destination


def _remove_partial(backup: Path) -> None:
    """Remove a partial backup. If that fails too, it is left: never worse
    than the backup error being reported.
    """
    with suppress(OSError):
        backup.unlink(missing_ok=True)


def os_reason(error: OSError) -> str:
    """The reason for ``error``, without the path it names."""
    return error.strerror or type(error).__name__
