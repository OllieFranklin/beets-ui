"""Connections to a library database that beets-ui opens itself, rather than
through Beets.

Each opens the file by URI, in one of SQLite's open modes, so that SQLite
itself refuses to create or change a file the mode does not allow. Each
waits for a lock as long as Beets' own connections do (``lock_timeout``).
"""

import sqlite3
from contextlib import closing, contextmanager
from typing import Literal
lazy from collections.abc import Generator
lazy from pathlib import Path

from beets_ui.library.config import lock_timeout

type FileMode = Literal["ro", "rw", "rwc"]
"""Read-only, read-write, and read-write creating a missing file."""


def database_uri(path: Path, mode: FileMode) -> str:
    """The URI that opens the database at ``path`` in ``mode``."""
    return f"{path.absolute().as_uri()}?mode={mode}"


@contextmanager
def read_only_connection(path: Path) -> Generator[sqlite3.Connection]:
    """A read-only connection to the database at ``path``, closed on exit.

    A missing file is not created: connecting fails with ``SQLITE_CANTOPEN``.
    """
    with closing(
        sqlite3.connect(database_uri(path, "ro"), uri=True, timeout=lock_timeout())
    ) as conn:
        yield conn
