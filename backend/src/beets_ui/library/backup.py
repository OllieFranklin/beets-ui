"""Backups of the library database, taken before beets-ui changes it at startup.

Migrating the library (``migration.py``) and cleaning up a half-imported album
(``recovery.py``) each take one first. See engineering/beets.md.
"""

import sqlite3
from contextlib import closing, suppress
from datetime import UTC, datetime
lazy from pathlib import Path

from beets_ui.library.reasons import os_reason


def backup_name(database: Path, now: datetime, purpose: str, attempt: int = 0) -> str:
    """The backup file's name, such as
    ``library.db.2026-12-21T120000Z.before-beets-2.15.0.bak``. A later
    attempt, when that name is taken, adds a number:
    ``library.db.2026-12-21T120000Z.before-import-cleanup.2.bak``.
    """
    number = f".{attempt + 1}" if attempt else ""
    return f"{database.name}.{now:%Y-%m-%dT%H%M%SZ}.{purpose}{number}.bak"


class BackupFailedError(Exception):
    """The backup could not be written. ``reason`` names no host path."""

    def __init__(self, path: Path, reason: str) -> None:
        self.reason: str = reason
        super().__init__(f"The library at {path} could not be backed up: {reason}")


_MAX_ATTEMPTS = 100
"""Names tried within one second before giving up."""


def backup_library(path: Path, purpose: str) -> Path:
    """Copy the database at ``path`` next to it, with SQLite's backup API, and
    return the copy's path. ``purpose`` names it, such as ``before-import-cleanup``.

    The copy is consistent even if the database has a journal. The backup
    file is created exclusively, so an existing file is never overwritten:
    if its name is taken, as by an earlier backup in the same second, a
    numbered name is tried. A partial copy is removed. Raises
    :class:`BackupFailedError`.
    """
    destination = _create(path, datetime.now(UTC), purpose)
    source_uri = f"{path.absolute().as_uri()}?mode=ro"
    try:
        with (
            closing(sqlite3.connect(source_uri, uri=True)) as source,
            closing(sqlite3.connect(destination)) as target,
        ):
            source.backup(target)
    except sqlite3.Error as error:
        _remove_partial(destination)
        raise BackupFailedError(path, str(error)) from error
    except OSError as error:
        _remove_partial(destination)
        raise BackupFailedError(path, os_reason(error)) from error
    return destination


def _create(path: Path, now: datetime, purpose: str) -> Path:
    """Create an empty backup file with the first free name, and return it."""
    for attempt in range(_MAX_ATTEMPTS):
        destination = path.with_name(backup_name(path, now, purpose, attempt))
        try:
            destination.touch(exist_ok=False)
        except FileExistsError:
            continue
        except OSError as error:
            raise BackupFailedError(path, os_reason(error)) from error
        return destination
    raise BackupFailedError(path, f"{_MAX_ATTEMPTS} backups were taken in one second")


def _remove_partial(backup: Path) -> None:
    """Remove a partial backup. If that fails too, it is left: never worse
    than the backup error being reported.
    """
    with suppress(OSError):
        backup.unlink(missing_ok=True)
