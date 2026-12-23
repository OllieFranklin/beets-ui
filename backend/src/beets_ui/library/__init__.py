"""The Beets library adapter.

This package is the only code that imports Beets (``beets``, ``mediafile``,
``confuse`` and ``mutagen``). Its public interface uses only beets-ui's own types, and every
value read from a library is validated. See ``engineering/beets.md``.
"""

from beets_ui.library.beets_db import BEETS_VERSION
from beets_ui.library.creation import create_library
from beets_ui.library.errors import (
    InvalidTrackError,
    LibraryBackupError,
    LibraryCreationError,
    LibraryCreationRefusedError,
    LibraryError,
    LibraryExistsError,
    LibraryMigrationError,
    LibraryMigrationUnsupportedError,
    LibraryNewerThanBeetsError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
    MusicDirNotEmptyError,
)
from beets_ui.library.import_errors import (
    AlbumNotCurrentError,
    CandidateNotFoundError,
    ImportAnswerRefusedError,
    ImportCleanupPendingError,
    ImportFolderNotFoundError,
    ImportRefusedError,
    ImportRunningError,
    InvalidImportFolderError,
    NotWaitingError,
)
from beets_ui.library.importer import Importer
from beets_ui.library.inbox_listing import list_inbox
from beets_ui.library.migration import Migrated, migrate_library
from beets_ui.library.paths import relative_report
from beets_ui.library.reader import Library, open_library
from beets_ui.library.recovery import clean_up_interrupted

__all__ = [
    "BEETS_VERSION",
    "AlbumNotCurrentError",
    "CandidateNotFoundError",
    "ImportAnswerRefusedError",
    "ImportCleanupPendingError",
    "ImportFolderNotFoundError",
    "ImportRefusedError",
    "ImportRunningError",
    "Importer",
    "InvalidImportFolderError",
    "InvalidTrackError",
    "Library",
    "LibraryBackupError",
    "LibraryCreationError",
    "LibraryCreationRefusedError",
    "LibraryError",
    "LibraryExistsError",
    "LibraryMigrationError",
    "LibraryMigrationUnsupportedError",
    "LibraryNewerThanBeetsError",
    "LibraryNotFoundError",
    "LibrarySchemaMismatchError",
    "LibraryUnreadableError",
    "Migrated",
    "MusicDirNotEmptyError",
    "NotWaitingError",
    "clean_up_interrupted",
    "create_library",
    "list_inbox",
    "migrate_library",
    "open_library",
    "relative_report",
]
