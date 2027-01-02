"""The Beets library adapter.

This package is the only code that imports Beets (``beets``, ``mediafile``,
``confuse`` and ``mutagen``). Its public interface uses only beets-ui's own types, and every
value read from a library is validated. See ``engineering/beets.md``.
"""

from beets_ui.library.beets_db import BEETS_VERSION
from beets_ui.library.config import MusicBrainzServer, MusicBrainzURLError, configure
from beets_ui.library.creation import create_library
from beets_ui.library.creation_errors import (
    LibraryCreationError,
    LibraryCreationRefusedError,
    LibraryExistsError,
    MusicDirNotEmptyError,
)
from beets_ui.library.errors import (
    InvalidTrackError,
    LibraryError,
    LibraryNotFoundError,
    LibraryNotMigratedError,
    LibrarySchemaMismatchError,
)
from beets_ui.library.import_errors import (
    ImportAnswerRefusedError,
    ImportRefusedError,
)
from beets_ui.library.import_target import ImportAreas
from beets_ui.library.importer import Importer
from beets_ui.library.inbox_listing import list_inbox
from beets_ui.library.migration import migrate_library
from beets_ui.library.paths import relative_report
from beets_ui.library.reader import Library, open_library
from beets_ui.library.recovery import clean_up_interrupted

__all__ = [
    "BEETS_VERSION",
    "ImportAnswerRefusedError",
    "ImportAreas",
    "ImportRefusedError",
    "Importer",
    "InvalidTrackError",
    "Library",
    "LibraryCreationError",
    "LibraryCreationRefusedError",
    "LibraryError",
    "LibraryExistsError",
    "LibraryNotFoundError",
    "LibraryNotMigratedError",
    "LibrarySchemaMismatchError",
    "MusicBrainzServer",
    "MusicBrainzURLError",
    "MusicDirNotEmptyError",
    "clean_up_interrupted",
    "configure",
    "create_library",
    "list_inbox",
    "migrate_library",
    "open_library",
    "relative_report",
]
