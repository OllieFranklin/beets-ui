"""Whether the data areas (``locations.py``) can be used: configured,
accessible and, for an import or a new library, writable.

Checked on each request, so an area mounted or fixed after startup is found.
beets-ui never creates an area, and creates a library only on a new install,
so a mistyped path is reported rather than mistaken for an empty library.
Each problem is an :class:`AreaUnavailableError`. See engineering/data-locations.md.
"""

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from beets_ui.library import LibraryExistsError, MusicDirNotEmptyError
from beets_ui.locations import (
    CONFIG_DIR_VARIABLE,
    INBOX_DIR_VARIABLE,
    LIBRARY_DATABASE,
    MUSIC_DIR_VARIABLE,
    Locations,
)
lazy from beets_ui.models.errors import (
    AreaUnavailableReason,
    ConfigDirProblem,
    CreationUnavailableReason,
)

type AreaProblem = ConfigDirProblem | AreaUnavailableReason | CreationUnavailableReason


class AreaUnavailableError(Exception):
    """A data area cannot be used. ``message`` names no host path; ``str()``
    adds it, for the server log.
    """

    def __init__(self, code: AreaProblem, message: str, path: Path | None = None) -> None:
        self.code: AreaProblem = code
        self.message: str = message
        super().__init__(message if path is None else f"{message} Path: {path}")


@dataclass(frozen=True)
class _Area:
    name: str
    variable: str
    not_configured: AreaProblem
    not_found: AreaProblem


_CONFIG = _Area("config", CONFIG_DIR_VARIABLE, "config_dir_not_configured", "config_dir_not_found")
_MUSIC = _Area("music", MUSIC_DIR_VARIABLE, "music_dir_not_configured", "music_dir_not_found")
_INBOX = _Area("inbox", INBOX_DIR_VARIABLE, "inbox_dir_not_configured", "inbox_dir_not_found")


@dataclass(frozen=True)
class ImportAreas:
    """The areas an import uses, each checked."""

    library: Path
    music_dir: Path
    inbox_dir: Path


def library_database(locations: Locations) -> Path:
    """The library database's path, in a configured and accessible config area.

    Whether the database itself exists is left to the library adapter.
    Raises :class:`AreaUnavailableError`.
    """
    return _accessible(locations.config_dir, _CONFIG) / LIBRARY_DATABASE


def import_areas(locations: Locations) -> ImportAreas:
    """The areas an import uses: each configured and accessible, and the music
    area, the config area and the library writable.

    Checked before an import starts: Beets adds each album to the library
    before copying its files, so a failed copy would leave it half-imported.
    Raises :class:`AreaUnavailableError` for the first problem.
    """
    library = library_database(locations)
    music_dir = _accessible(locations.music_dir, _MUSIC)
    inbox_dir = _accessible(locations.inbox_dir, _INBOX)
    if not _is_writable_dir(music_dir):
        raise AreaUnavailableError(
            "music_dir_not_writable",
            "The music directory cannot be written to: imports copy files into it.",
            music_dir,
        )
    if not _is_writable_dir(library.parent) or not _is_writable_file(library):
        raise AreaUnavailableError(
            "library_not_writable",
            "The library database, or the config directory that holds it, cannot be written to.",
            library,
        )
    return ImportAreas(library=library, music_dir=music_dir, inbox_dir=inbox_dir)


def inbox_dir(locations: Locations) -> Path:
    """The inbox, configured and accessible. Raises :class:`AreaUnavailableError`."""
    return _accessible(locations.inbox_dir, _INBOX)


def creation_target(locations: Locations) -> Path:
    """Where to create a library on a new install: in a configured, accessible
    and writable config area, with a configured, accessible and writable
    music area beside it.

    Raises :class:`AreaUnavailableError` for the first problem,
    :class:`~beets_ui.library.LibraryExistsError` if the library exists, and
    :class:`~beets_ui.library.MusicDirNotEmptyError` if the music area holds
    files: then the config area is more likely mounted in the wrong place
    than new. See engineering/data-locations.md.
    """
    config_dir = _accessible(locations.config_dir, _CONFIG)
    if not _is_writable_dir(config_dir):
        raise AreaUnavailableError(
            "config_dir_not_writable",
            "The config directory cannot be written to: the library is created in it.",
            config_dir,
        )
    database = config_dir / LIBRARY_DATABASE
    if database.exists():
        raise LibraryExistsError(database)
    music_dir = _accessible(locations.music_dir, _MUSIC)
    if not _is_writable_dir(music_dir):
        raise AreaUnavailableError(
            "music_dir_not_writable",
            "The music directory cannot be written to: imports copy files into it.",
            music_dir,
        )
    if _holds_files(music_dir):
        raise MusicDirNotEmptyError(music_dir)
    return database


def _accessible(path: Path | None, area: _Area) -> Path:
    if path is None:
        raise AreaUnavailableError(
            area.not_configured, f"No {area.name} directory is configured: set {area.variable}."
        )
    if not is_accessible_dir(path):
        raise AreaUnavailableError(
            area.not_found,
            f"The {area.name} directory does not exist or is not an accessible directory.",
            path,
        )
    return path


def is_accessible_dir(path: Path) -> bool:
    """Whether ``path`` is a directory this process can open and list.

    Opening it, rather than ``Path.is_dir()``, also catches a directory that
    exists but cannot be read, such as a host folder mounted without
    permissions for the container's user. Otherwise the database inside it
    would look missing.
    """
    try:
        with os.scandir(path):
            return True
    except OSError:
        return False


def _is_writable_dir(path: Path) -> bool:
    """Whether this process can create a file in the directory ``path``.

    Tried rather than checked with ``os.access``, which misses Windows ACLs.
    The temporary file is removed at once.
    """
    try:
        with tempfile.TemporaryFile(dir=path):
            return True
    except OSError:
        return False


def _is_writable_file(path: Path) -> bool:
    """Whether this process can open the file ``path`` for writing, without
    writing to it. A missing file is reported elsewhere, so it counts as writable.
    """
    try:
        with path.open("r+b"):
            return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


_DISK_ROOT_FOLDERS = frozenset({"lost+found", "$RECYCLE.BIN", "System Volume Information"})
"""Folders a file system keeps at the root of a disk, which never hold music.
A new disk mounted as the music folder has one, often one the app's user
cannot list (``lost+found`` is root's, mode 0700).
"""


def _holds_files(directory: Path, *, top: bool = True) -> bool:
    """Whether ``directory`` holds a file at any depth, other than hidden files
    and folders (names starting with ``.``), such as ``.DS_Store`` or a NAS's
    ``.snapshot``, and, at the top level only, the folders of
    :data:`_DISK_ROOT_FOLDERS`. Those are skipped by name, without listing
    them. Empty folders don't count.

    Anything that is not a folder counts as a file, a link to a folder too. A
    folder that cannot be listed counts as holding files: what is in it is
    unknown.
    """
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name.startswith(".") or (top and entry.name in _DISK_ROOT_FOLDERS):
                    continue
                if not entry.is_dir(follow_symlinks=False) or _holds_files(
                    Path(entry.path), top=False
                ):
                    return True
    except OSError:
        return True
    return False
