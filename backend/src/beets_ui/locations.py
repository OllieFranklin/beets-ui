"""Where beets-ui keeps its data: three areas, each set by its own variable.

This module is the only definition of the areas, their environment variables
and the library database's file name. See ``engineering/data-locations.md``.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Self
lazy from collections.abc import Mapping

CONFIG_DIR_VARIABLE = "BEETS_UI_CONFIG_DIR"
MUSIC_DIR_VARIABLE = "BEETS_UI_MUSIC_DIR"
INBOX_DIR_VARIABLE = "BEETS_UI_INBOX_DIR"

LIBRARY_DATABASE = "library.db"
"""The library database's file name inside the config area."""

IMPORT_RECORD = "import-saving.json"
"""The record of the album an import is saving, next to the library database.
It is written as ``import-saving.json.new`` and then renamed.
"""


@dataclass(frozen=True)
class Locations:
    """The data areas. None means the area is not configured.

    beets-ui never creates an area or anything in it on its own, so a mistyped
    path is reported rather than mistaken for an empty library.
    """

    config_dir: Path | None
    """The library database (:data:`LIBRARY_DATABASE`) and, reserved, the Beets config."""
    music_dir: Path | None
    """The music library, which imports copy files into."""
    inbox_dir: Path | None
    """Files waiting to be imported. Only ever read."""

    @classmethod
    def from_environment(cls, environ: Mapping[str, str]) -> Self:
        return cls(
            config_dir=path_from_environment(environ, CONFIG_DIR_VARIABLE),
            music_dir=path_from_environment(environ, MUSIC_DIR_VARIABLE),
            inbox_dir=path_from_environment(environ, INBOX_DIR_VARIABLE),
        )


def path_from_environment(environ: Mapping[str, str], name: str) -> Path | None:
    """The path in variable ``name``, or None if it is unset or empty."""
    value = environ.get(name)
    return Path(value) if value else None
