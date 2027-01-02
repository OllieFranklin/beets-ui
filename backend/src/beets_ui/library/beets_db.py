"""The one place where beets-ui touches Beets' database code.

Importing this module isolates Beets from its environment: it replaces
Beets' global configuration with beets-ui's own (``config.py``), before any
Beets code reads it. Plugins are never loaded: only Beets' command line
loads them.

Beets' own backups before data migrations are turned off there: they run
only before data migrations, after Beets has already added columns and
indexes. ``migration.py`` takes one backup of its own before Beets opens a
library for writing. Reading and importing refuse a library that would need
a migration before Beets opens it, so none runs there.
"""

import logging
import sqlite3
from pathlib import Path
from typing import Literal, override
lazy from collections.abc import Sequence

import beets
from beets.dbcore.db import DBAccessError
from beets.library import Library

from beets_ui.library.config import configure
from beets_ui.library.errors import (
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)
from beets_ui.library.sqlite import FileMode, database_uri

configure()

logger = logging.getLogger(__name__)

BEETS_VERSION: str = beets.__version__
"""The pinned Beets version, which names migration backups."""

type OpenMode = FileMode | Literal["memory"]
"""SQLite's open modes (``sqlite.py``). Only building a new library creates a
missing file (``"rwc"``). ``"memory"`` opens a new in-memory database,
whatever the path.
"""


class ScopedBeetsLibrary(Library):
    """A Beets library whose SQLite connections beets-ui opens and closes.

    Beets opens one connection per thread and never closes them, which leaks
    file handles. This subclass records each connection so that ``close``
    can release them.

    Every connection is opened in SQLite's ``mode``. In ``"ro"`` neither Beets
    nor beets-ui can change the file. Only ``"rwc"`` creates a missing file;
    otherwise opening it fails (``SQLITE_CANTOPEN``). If Beets tries to write
    while opening a read-only library (to create or alter tables, or migrate
    data), opening fails with :class:`LibrarySchemaMismatchError`. Every other
    SQLite or Beets database error becomes :class:`LibraryNotFoundError` or
    :class:`LibraryUnreadableError`, so none escapes the adapter.

    ``music_dir`` is the folder Beets copies files into, and stores their paths
    relative to. It is never Beets' global music folder: code that reads or
    writes item paths runs inside :meth:`music_dir_context`. Without one,
    the database's own folder is given, so that Beets does not fall back to
    the user's home; reading tracks does not use it.
    """

    def __init__(self, path: Path, *, mode: OpenMode, music_dir: Path | None = None) -> None:
        self._mode: OpenMode = mode
        self._opened: list[sqlite3.Connection] = []
        directory = path.parent if music_dir is None else music_dir
        try:
            super().__init__(path, directory=directory, set_music_dir=False)
        except (DBAccessError, sqlite3.DatabaseError) as error:
            self.close()
            if mode == "ro" and _is_write_refusal(error):
                raise LibrarySchemaMismatchError(
                    path, ["Beets tried to modify it on opening"]
                ) from error
            if _is_cannot_open(error):
                raise LibraryNotFoundError(path) from error
            raise LibraryUnreadableError(path, str(error)) from error
        except BaseException:
            self.close()
            raise

    @override
    def _create_connection(self) -> sqlite3.Connection:
        if self._mode == "memory":
            conn = sqlite3.connect(":memory:", check_same_thread=False)
        else:
            conn = sqlite3.connect(
                database_uri(Path(self.path), self._mode),
                uri=True,
                check_same_thread=False,
                # Beets' own connections wait this long for a lock (its
                # ``timeout`` setting, see ``config.lock_timeout``).
                timeout=self.timeout,
            )
        self._opened.append(conn)
        self.add_functions(conn)
        conn.row_factory = sqlite3.Row
        return conn

    def all_items(self) -> Sequence[object]:
        """Every item in the library, loaded by Beets."""
        try:
            return tuple(self.items())
        except (DBAccessError, sqlite3.DatabaseError) as error:
            raise LibraryUnreadableError(Path(self.path), str(error)) from error

    def sqlite_connection(self) -> sqlite3.Connection:
        """The current thread's connection, opened by Beets."""
        return self._connection()

    def discard_changes(self) -> None:
        """Roll back what the current transaction has changed. Beets commits a
        transaction even when an exception leaves it, so if rolling back fails,
        the connections are closed, which also discards it. Beets then opens
        another.
        """
        try:
            self.sqlite_connection().rollback()
        except sqlite3.Error:
            logger.exception("Rolling back %s failed: closing its connections", self.path)
            self._close()

    def close(self) -> None:
        """Close every connection this library opened."""
        for conn in self._opened:
            conn.close()
        self._opened.clear()


# Beets wraps some SQLite errors in DBAccessError, keeping only the message.


def _is_write_refusal(error: DBAccessError | sqlite3.DatabaseError) -> bool:
    if isinstance(error, DBAccessError):
        return str(error).startswith("attempt to write a readonly database")
    return error.sqlite_errorcode & 0xFF == sqlite3.SQLITE_READONLY


def _is_cannot_open(error: DBAccessError | sqlite3.DatabaseError) -> bool:
    if isinstance(error, DBAccessError):
        return str(error).startswith("unable to open database file")
    return error.sqlite_errorcode & 0xFF == sqlite3.SQLITE_CANTOPEN
