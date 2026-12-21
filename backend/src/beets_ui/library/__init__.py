"""The Beets library adapter.

This package is the only code that imports Beets (``beets``, ``mediafile``,
``confuse``). Its public interface uses only beets-ui's own types, and every
value read from a library is validated. See ``engineering/beets.md``.
"""

from beets_ui.library.errors import (
    InvalidTrackError,
    LibraryBackupError,
    LibraryError,
    LibraryMigrationError,
    LibraryMigrationUnsupportedError,
    LibraryNewerThanBeetsError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)
from beets_ui.library.migration import Migrated, migrate_library
from beets_ui.library.reader import Library, Track, open_library

__all__ = [
    "InvalidTrackError",
    "Library",
    "LibraryBackupError",
    "LibraryError",
    "LibraryMigrationError",
    "LibraryMigrationUnsupportedError",
    "LibraryNewerThanBeetsError",
    "LibraryNotFoundError",
    "LibrarySchemaMismatchError",
    "LibraryUnreadableError",
    "Migrated",
    "Track",
    "migrate_library",
    "open_library",
]
