"""Open a Beets library without changing it, and read its tracks strictly."""

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from functools import cache
from typing import Annotated, ClassVar
lazy from collections.abc import Generator, Set
lazy from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.errors import (
    InvalidTrackError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
)


class Track(BaseModel):
    """A track in the library."""

    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid", frozen=True)

    id: int
    title: str | None = Field(description="None when the track has no title.")
    artist: str | None = Field(description="None when the track has no artist.")
    album: str | None = Field(description="None when the track has no album.")
    length: float = Field(ge=0, allow_inf_nan=False, description="Duration in seconds.")


class _StoredItem(BaseModel):
    """An item's row exactly as Beets stores it.

    Strict: Beets' own loader silently turns NULL, a blob or text in a number
    column into a default value, so the raw row is validated here instead.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")

    id: int
    title: str
    artist: str
    album: str
    length: Annotated[float, Field(ge=0, allow_inf_nan=False)]

    def to_track(self) -> Track:
        # Beets stores a missing text field as an empty string.
        return Track(
            id=self.id,
            title=self.title or None,
            artist=self.artist or None,
            album=self.album or None,
            length=self.length,
        )


# The columns read from the items table, in the order the query selects them.
_TRACK_FIELDS = tuple(_StoredItem.model_fields)

_Rows = TypeAdapter(list[tuple[object, ...]])
_Pairs = TypeAdapter(list[tuple[str, str]])
_Triples = TypeAdapter(list[tuple[str, str, str]])
_ItemKeys = TypeAdapter(list[tuple[int, str]])


@dataclass(frozen=True)
class _Schema:
    columns: frozenset[tuple[str, str, str]]
    """(table, column, declared type) for every table."""
    indexes: frozenset[tuple[str, str, str]]
    """(index, table, column) for every index."""
    migrations: frozenset[tuple[str, str]]
    """(migration, table) for every data migration Beets has recorded."""

    def differences_from(self, expected: _Schema) -> list[str]:
        return [
            *_describe("column", expected.columns, self.columns),
            *_describe("index", expected.indexes, self.indexes),
            *_describe("migration", expected.migrations, self.migrations),
        ]


def _describe(kind: str, expected: Set[tuple[str, ...]], actual: Set[tuple[str, ...]]) -> list[str]:
    missing = [f"missing {kind} {'/'.join(entry)}" for entry in sorted(expected - actual)]
    unexpected = [f"unexpected {kind} {'/'.join(entry)}" for entry in sorted(actual - expected)]
    return missing + unexpected


def _query(conn: sqlite3.Connection, sql: str, params: tuple[str, ...] = ()) -> list[object]:
    cursor = conn.cursor()
    cursor.row_factory = None
    rows: list[object] = cursor.execute(sql, params).fetchall()
    return rows


def _read_schema(conn: sqlite3.Connection) -> _Schema:
    columns = _Triples.validate_python(
        _query(
            conn,
            """
            SELECT t.name, c.name, c.type
            FROM sqlite_schema AS t JOIN pragma_table_info(t.name) AS c
            WHERE t.type = 'table' AND t.name NOT LIKE 'sqlite_%'
            """,
        )
    )
    indexes = _Triples.validate_python(
        _query(
            conn,
            """
            SELECT i.name, i.tbl_name, coalesce(c.name, '')
            FROM sqlite_schema AS i JOIN pragma_index_info(i.name) AS c
            WHERE i.type = 'index'
            """,
        )
    )
    has_migrations = any(table == "migrations" for table, _, _ in columns)
    migrations = (
        _Pairs.validate_python(_query(conn, "SELECT name, table_name FROM migrations"))
        if has_migrations
        else []
    )
    return _Schema(frozenset(columns), frozenset(indexes), frozenset(migrations))


@cache
def _expected_schema() -> _Schema:
    """The schema the pinned Beets version gives a new library."""
    reference = ScopedBeetsLibrary(":memory:", read_only=False)
    try:
        return _read_schema(reference.sqlite_connection())
    finally:
        reference.close()


def _schema_on_disk(path: Path) -> _Schema:
    uri = f"{path.absolute().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        return _read_schema(conn)


class Library:
    """An open Beets library. Obtain one from :func:`open_library`."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection: sqlite3.Connection = connection

    def tracks(self) -> list[Track]:
        """Every track in the library, ordered by id.

        Raises :class:`InvalidTrackError` for the first item that is not a
        valid track. No partial or defaulted data is returned.
        """
        # Beets ignores a flexible attribute named like a fixed field, so the
        # stored value is ambiguous.
        shadowing = _ItemKeys.validate_python(
            _query(
                self._connection,
                """
                SELECT a.entity_id, a.key
                FROM item_attributes AS a JOIN items AS i ON i.id = a.entity_id
                WHERE a.key IN (SELECT value FROM json_each(?))
                ORDER BY a.entity_id, a.key
                LIMIT 1
                """,
                (json.dumps(_TRACK_FIELDS),),
            )
        )
        if shadowing:
            item_id, key = shadowing[0]
            raise InvalidTrackError(
                item_id, key, "a flexible attribute has the same name as the field"
            )

        rows = _Rows.validate_python(
            _query(
                self._connection,
                "SELECT id, title, artist, album, length FROM items ORDER BY id",
            )
        )
        return [_to_track(row) for row in rows]


def _to_track(row: tuple[object, ...]) -> Track:
    values = dict(zip(_TRACK_FIELDS, row, strict=True))
    try:
        return _StoredItem.model_validate(values).to_track()
    except ValidationError as error:
        first = error.errors()[0]
        item_id = values["id"]
        if not isinstance(item_id, int):
            raise
        raise InvalidTrackError(item_id, str(first["loc"][0]), first["msg"]) from error


@contextmanager
def open_library(path: Path) -> Generator[Library]:
    """Open the Beets library database at ``path`` for reading.

    The file is never modified or created. Raises
    :class:`LibraryNotFoundError` if it does not exist, and
    :class:`LibrarySchemaMismatchError` if it is not in the schema of the
    pinned Beets version (which Beets would otherwise migrate on opening).
    """
    if not path.is_file():
        raise LibraryNotFoundError(path)
    # Compared before Beets sees the file, so Beets' schema setup and data
    # migrations never start on a library that differs.
    try:
        on_disk = _schema_on_disk(path)
    except sqlite3.DatabaseError as error:
        code = error.sqlite_errorcode & 0xFF
        if code == sqlite3.SQLITE_CANTOPEN:
            raise LibraryNotFoundError(path) from error
        if code == sqlite3.SQLITE_NOTADB:
            raise LibrarySchemaMismatchError(path, ["not an SQLite database"]) from error
        raise
    differences = on_disk.differences_from(_expected_schema())
    if differences:
        raise LibrarySchemaMismatchError(path, differences)

    beets_library = ScopedBeetsLibrary(path, read_only=True)
    try:
        yield Library(beets_library.sqlite_connection())
    finally:
        beets_library.close()
