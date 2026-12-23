"""Build a new, empty library with the pinned Beets version.

The one way beets-ui creates a library. Building one is not migration: Beets
gives a new library its current schema, so reading accepts it and startup
finds nothing to migrate. See ``engineering/beets.md``.
"""

import os
import tempfile
from contextlib import suppress
from pathlib import Path

from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.errors import (
    LibraryCreationError,
    LibraryError,
    LibraryExistsError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)
from beets_ui.library.reasons import os_reason
from beets_ui.library.schema import pending_changes


def create_library(path: Path) -> None:
    """Create an empty library at ``path``, which must not exist yet.

    Beets builds it in a temporary file next to ``path``, which is then
    hard-linked to ``path``: a link never replaces an existing file, so of
    two calls at once exactly one succeeds. The temporary name is removed
    either way, so a failure leaves neither file.

    Raises :class:`LibraryExistsError` if ``path`` exists, before or at the
    moment of linking, and :class:`LibraryCreationError` for any other
    failure, such as a config folder that cannot be written or a file
    system without hard links.
    """
    if path.exists():
        raise LibraryExistsError(path)
    try:
        fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".new")
    except OSError as error:
        raise LibraryCreationError(path, os_reason(error)) from error
    os.close(fd)
    building = Path(name)
    try:
        _build(path, building)
        try:
            os.link(building, path)
        except FileExistsError as error:
            raise LibraryExistsError(path) from error
        except OSError as error:
            raise LibraryCreationError(path, os_reason(error)) from error
    finally:
        _remove(building)


def _build(path: Path, building: Path) -> None:
    """Let Beets give the empty file ``building`` its schema, and check that
    reading would accept it as it is.
    """
    try:
        # SQLite takes an empty file for a new database, which Beets fills.
        ScopedBeetsLibrary(building, mode="rw").close()
        changes = pending_changes(building)
    except LibraryError as error:
        raise LibraryCreationError(path, _reason(error)) from error
    except Exception as error:
        # Beets' schema code is not beets-ui's, and may raise anything. Only
        # the type is reported: the message may name a host path. The full
        # exception is chained, for the server log.
        raise LibraryCreationError(path, type(error).__name__) from error
    if changes:
        raise LibraryCreationError(path, "Beets left " + "; ".join(changes))


def _reason(error: LibraryError) -> str:
    """The reason for ``error``, without the path it names."""
    match error:
        case LibraryUnreadableError():
            return error.reason
        case LibrarySchemaMismatchError():
            return "; ".join(error.differences)
        case _:
            return type(error).__name__


def _remove(building: Path) -> None:
    """Remove the temporary file, and a journal SQLite may have left beside it.

    If that fails, they are left: hidden names, never taken for the library.
    """
    for leftover in (building, building.with_name(building.name + "-journal")):
        with suppress(OSError):
            leftover.unlink(missing_ok=True)
