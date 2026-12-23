"""Errors raised by the library adapter about creating a library: a failure,
or a refusal to create one in what may be the wrong place.

Each has a message that names no host path, for the API client; the
refusals also have their error code (``models/errors.py``). ``str()`` adds
the path, for the server log.
"""

from typing import ClassVar, final
lazy from pathlib import Path

from beets_ui.library.errors import CodedError
lazy from beets_ui.models.errors import CreationRefusal


@final
class LibraryCreationError(Exception):
    """A new library could not be created. Nothing was left behind.

    Not a :class:`~beets_ui.library.errors.LibraryError`: no library was there to be unavailable.
    ``reason`` names no host path.
    """

    def __init__(self, path: Path, reason: str) -> None:
        self.path: Path = path
        self.reason: str = reason
        self.message: str = f"The library could not be created: {reason}"
        super().__init__(f"{self.message} Library: {path}")


class LibraryCreationRefusedError(CodedError, abstract=True):
    """A library was not created, to avoid one in the wrong place. Nothing was
    written. ``str()`` adds the path, for the server log.
    """

    code: ClassVar[CreationRefusal]

    def __init__(self, path: Path, message: str) -> None:
        self.path: Path = path
        self.message: str = message
        super().__init__(f"{message} Path: {path}")


@final
class LibraryExistsError(LibraryCreationRefusedError):
    """A library database already exists where a new one was to be created.
    It was left unchanged.
    """

    code = "library_exists"

    def __init__(self, path: Path) -> None:
        super().__init__(path, "The config directory already has a library database.")


@final
class MusicDirNotEmptyError(LibraryCreationRefusedError):
    """The music area holds files, so the install is not new: the config area
    may be mounted in the wrong place, and a new library would hide the real one.
    """

    code = "music_dir_not_empty"

    def __init__(self, music_dir: Path) -> None:
        super().__init__(
            music_dir,
            (
                "The music directory already holds files, so this isn't a new install: the "
                "config directory may be mounted in the wrong place."
            ),
        )
