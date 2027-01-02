"""Where an import saves albums: the areas it uses, and the library it
writes to.
"""

from dataclasses import dataclass
lazy from pathlib import Path

from beets_ui.library.saving import record_path
lazy from beets_ui.library.beets_db import ScopedBeetsLibrary


@dataclass(frozen=True)
class ImportAreas:
    """The areas an import uses: the library database, the music area it
    copies into, and the inbox it reads from.
    """

    library: Path
    music_dir: Path
    inbox_dir: Path

    @property
    def record(self) -> Path:
        """The record of the album being saved (``saving.py``)."""
        return record_path(self.library)


@dataclass(frozen=True)
class ImportTarget:
    """Where an import saves albums."""

    areas: ImportAreas
    beets_library: ScopedBeetsLibrary
    """The library, opened for writing, for this import only."""
