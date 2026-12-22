"""The one place where beets-ui touches Beets' database code.

Importing this module isolates Beets from its environment. Beets keeps a
global, lazily read configuration (``beets.config``) that would otherwise come
from ``BEETSDIR`` or the user's home directory. It is replaced here, before any
Beets code reads it, by Beets' built-in defaults alone. Plugins are never
loaded: only Beets' command line loads them.

Beets' own backups before data migrations are turned off: they run only
before data migrations, after Beets has already added columns and indexes.
``migration.py`` takes one backup of its own before Beets opens a library for
writing. Reading refuses a library that would need a migration before Beets
opens it, so none runs there.
"""

import sqlite3
from pathlib import Path
from typing import override
lazy from collections.abc import Sequence

import beets
from beets.dbcore.db import DBAccessError
from beets.library import Library

from beets_ui.library.errors import (
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)

beets.config.clear()
beets.config.read(user=False, defaults=True)
beets.config.set({"create_backup_before_migrations": False})

BEETS_VERSION: str = beets.__version__
"""The pinned Beets version, which names migration backups."""


class ScopedBeetsLibrary(Library):
    """A Beets library whose SQLite connections beets-ui opens and closes.

    Beets opens one connection per thread and never closes them, which leaks
    file handles. This subclass records each connection so that ``close``
    can release them.

    With ``read_only``, every connection is opened in SQLite's read-only
    mode, so neither Beets nor beets-ui can change the file, and a missing file
    is not created (``SQLITE_CANTOPEN``). If Beets tries to write while opening
    it (to create or alter tables, or migrate data), opening fails with
    :class:`LibrarySchemaMismatchError`. Every other SQLite or Beets database
    error becomes :class:`LibraryNotFoundError` or
    :class:`LibraryUnreadableError`, so none escapes the adapter.
    """

    def __init__(self, path: Path | str, *, read_only: bool) -> None:
        self._read_only: bool = read_only
        self._opened: list[sqlite3.Connection] = []
        # The music directory is not used to read the database. It is given
        # explicitly so that Beets does not fall back to the user's home.
        directory = Path(path).parent
        try:
            super().__init__(path, directory=directory, set_music_dir=False)
        except (DBAccessError, sqlite3.DatabaseError) as error:
            self.close()
            if read_only and _is_write_refusal(error):
                raise LibrarySchemaMismatchError(
                    Path(path), ["Beets tried to modify it on opening"]
                ) from error
            if _is_cannot_open(error):
                raise LibraryNotFoundError(Path(path)) from error
            raise LibraryUnreadableError(Path(path), str(error)) from error
        except BaseException:
            self.close()
            raise

    @override
    def _create_connection(self) -> sqlite3.Connection:
        if self._read_only:
            conn = sqlite3.connect(
                f"{Path(self.path).absolute().as_uri()}?mode=ro",
                uri=True,
                check_same_thread=False,
            )
        else:
            conn = sqlite3.connect(self.path, check_same_thread=False)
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
