"""The Beets library adapter.

This package is the only code that imports Beets (``beets``, ``mediafile``,
``confuse``). Its public interface uses only beets-ui's own types, and every
value read from a library is validated. See the "Beets integration" section of
``engineering/architecture.md``.
"""

from beets_ui.library.errors import (
    InvalidTrackError,
    LibraryError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)
from beets_ui.library.reader import Library, Track, open_library

__all__ = [
    "InvalidTrackError",
    "Library",
    "LibraryError",
    "LibraryNotFoundError",
    "LibrarySchemaMismatchError",
    "LibraryUnreadableError",
    "Track",
    "open_library",
]
