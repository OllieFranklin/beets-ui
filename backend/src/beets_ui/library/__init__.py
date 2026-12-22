"""The Beets library adapter.

This package is the only code that imports Beets (``beets``, ``mediafile``,
``confuse`` and ``mutagen``). Its public interface uses only beets-ui's own types, and every
value read from a library is validated. See ``engineering/beets.md``.
"""

from beets_ui.library.errors import (
    ImportCleanupPendingError,
    ImportFolderNotFoundError,
    ImportRefusedError,
    ImportRunningError,
    InvalidImportFolderError,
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
from beets_ui.library.importer import (
    ImportedAlbum,
    Importer,
    ImportFailed,
    ImportFinished,
    ImportInterrupted,
    ImportRunning,
    ImportStatus,
    LeftOutFile,
    LeftOutReason,
    SkippedAlbum,
    report_path,
)
from beets_ui.library.migration import Migrated, migrate_library
from beets_ui.library.reader import Library, Track, open_library
from beets_ui.library.recovery import InterruptedAlbum, clean_up_interrupted

__all__ = [
    "ImportCleanupPendingError",
    "ImportFailed",
    "ImportFinished",
    "ImportFolderNotFoundError",
    "ImportInterrupted",
    "ImportRefusedError",
    "ImportRunning",
    "ImportRunningError",
    "ImportStatus",
    "ImportedAlbum",
    "Importer",
    "InterruptedAlbum",
    "InvalidImportFolderError",
    "InvalidTrackError",
    "LeftOutFile",
    "LeftOutReason",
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
    "SkippedAlbum",
    "Track",
    "clean_up_interrupted",
    "migrate_library",
    "open_library",
    "report_path",
]
