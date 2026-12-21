"""Build Beets libraries for tests and the demo library, from a list of tracks.

The one way to build a library: tests and ``tests/seed.py`` both use it.

The only test module allowed to import Beets (see test_beets_boundary.py).
Libraries are written by Beets' own API, so they are exactly what the pinned
Beets version produces. No database file is committed.
"""

from dataclasses import dataclass
lazy from collections.abc import Sequence
lazy from pathlib import Path

from beets.library import Item

from beets_ui.library.beets_db import ScopedBeetsLibrary


@dataclass(frozen=True)
class TrackSpec:
    """A track to store. An empty string is how Beets stores a missing value."""

    title: str
    artist: str = ""
    album: str = ""
    length: float = 0.0


def build_library(path: Path, tracks: Sequence[TrackSpec]) -> list[int]:
    """Create a library at ``path`` holding ``tracks``, and return their ids."""
    library = ScopedBeetsLibrary(path, read_only=False)
    try:
        ids: list[int] = []
        for track in tracks:
            item = Item(
                title=track.title, artist=track.artist, album=track.album, length=track.length
            )
            item_id = library.add(item)
            assert item_id is not None
            ids.append(item_id)
        return ids
    finally:
        library.close()
