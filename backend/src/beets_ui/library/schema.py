"""Compare a library's schema with the one the pinned Beets version gives it.

Read over a read-only SQLite connection, before Beets sees the file, so that
neither reading nor deciding whether to migrate changes it.
"""

import sqlite3
from dataclasses import dataclass
from functools import cache
lazy from collections.abc import Set
lazy from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.errors import (
    LibraryNewerThanBeetsError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)
from beets_ui.library.sqlite import read_only_connection

_Pairs = TypeAdapter(list[tuple[str, str]])


@dataclass(frozen=True)
class _Schema:
    columns: frozenset[tuple[str, str]]
    """(table, column) for every table. Declared types are not compared."""
    indexes: frozenset[tuple[str, str]]
    """(index, table) for every index."""
    migrations: frozenset[tuple[str, str]]
    """(migration, table) for every data migration Beets has recorded."""

    def pending(self, expected: _Schema) -> list[str]:
        """What Beets would change on opening this library.

        Beets creates missing tables, columns and indexes, and runs unrecorded
        data migrations. Extra columns, tables and indexes, and different
        declared types, Beets leaves alone: libraries upgraded from older
        versions keep them, because SQLite cannot change a declared type and
        Beets never drops a column.
        """
        return [
            *_entries("missing column", expected.columns - self.columns),
            *_entries("missing index", expected.indexes - self.indexes),
            *_entries("unrecorded migration", expected.migrations - self.migrations),
        ]

    def unknown_migrations(self, expected: _Schema) -> list[str]:
        """Recorded migrations the pinned Beets does not know: a newer Beets wrote it."""
        return _entries("unknown migration", self.migrations - expected.migrations)


def _entries(kind: str, entries: Set[tuple[str, str]]) -> list[str]:
    return [f"{kind} {'/'.join(entry)}" for entry in sorted(entries)]


def unrecorded_migration(name: str, table: str) -> str:
    """How :func:`pending_changes` lists data migration ``name`` on ``table``."""
    [entry] = _entries("unrecorded migration", {(name, table)})
    return entry


def _query(conn: sqlite3.Connection, sql: str) -> list[object]:
    cursor = conn.cursor()
    cursor.row_factory = None
    rows: list[object] = cursor.execute(sql).fetchall()
    return rows


def _read_schema(conn: sqlite3.Connection) -> _Schema:
    columns = _Pairs.validate_python(
        _query(
            conn,
            """
            SELECT t.name, c.name
            FROM sqlite_schema AS t JOIN pragma_table_info(t.name) AS c
            WHERE t.type = 'table' AND t.name NOT LIKE 'sqlite_%'
            """,
        )
    )
    indexes = _Pairs.validate_python(
        _query(conn, "SELECT name, tbl_name FROM sqlite_schema WHERE type = 'index'")
    )
    has_migrations = ("migrations", "name") in columns
    migrations = (
        _Pairs.validate_python(_query(conn, "SELECT name, table_name FROM migrations"))
        if has_migrations
        else []
    )
    return _Schema(frozenset(columns), frozenset(indexes), frozenset(migrations))


@cache
def _expected_schema() -> _Schema:
    """The schema the pinned Beets version gives a new library."""
    reference = ScopedBeetsLibrary(Path(":memory:"), mode="memory")
    try:
        return _read_schema(reference.sqlite_connection())
    finally:
        reference.close()


def _schema_on_disk(path: Path) -> _Schema:
    try:
        with read_only_connection(path) as conn:
            return _read_schema(conn)
    except sqlite3.DatabaseError as error:
        code = error.sqlite_errorcode & 0xFF
        if code == sqlite3.SQLITE_CANTOPEN:
            raise LibraryNotFoundError(path) from error
        if code == sqlite3.SQLITE_NOTADB:
            raise LibrarySchemaMismatchError(path, ["not an SQLite database"]) from error
        raise LibraryUnreadableError(path, str(error)) from error
    except ValidationError as error:
        # For example a NULL migration name, in a table Beets did not create.
        raise LibraryUnreadableError(
            path, "its schema or migrations table has unexpected contents"
        ) from error


def pending_changes(path: Path) -> list[str]:
    """What Beets would change on opening the library at ``path``; empty if nothing.

    The file is never modified or created. Raises
    :class:`LibraryNewerThanBeetsError` if a newer Beets version wrote it,
    :class:`LibraryNotFoundError` if it does not exist,
    :class:`LibrarySchemaMismatchError` if it is not an SQLite database, and
    :class:`LibraryUnreadableError` for any other database error.
    """
    if not path.is_file():
        raise LibraryNotFoundError(path)
    on_disk = _schema_on_disk(path)
    expected = _expected_schema()
    unknown = on_disk.unknown_migrations(expected)
    if unknown:
        raise LibraryNewerThanBeetsError(path, unknown)
    return on_disk.pending(expected)


def require_current(path: Path) -> None:
    """Refuse the library at ``path`` if Beets would change it on opening it.

    Checked before Beets opens it: Beets would migrate it, and only startup
    migrates (``migration.py``). Raises :class:`LibrarySchemaMismatchError`,
    and the errors of :func:`pending_changes`.
    """
    changes = pending_changes(path)
    if changes:
        raise LibrarySchemaMismatchError(path, changes)
