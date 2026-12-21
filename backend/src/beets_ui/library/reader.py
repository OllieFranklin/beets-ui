"""Open a Beets library without changing it, and read its tracks through Beets."""

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from functools import cache
from typing import Annotated, ClassVar
lazy from collections.abc import Callable, Generator, Iterable, Set
lazy from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.errors import (
    InvalidTrackError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)


class Track(BaseModel):
    """A track in the library."""

    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid", frozen=True)

    id: int
    title: str | None = Field(description="None when the track has no title.")
    artist: str | None = Field(description="None when the track has no artist.")
    album: str | None = Field(description="None when the track has no album.")
    length: float = Field(ge=0, allow_inf_nan=False, description="Duration in seconds.")


class _ItemId(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)

    id: int


class _BeetsItem(BaseModel):
    """The fields of a Beets ``Item`` that make up a track, as Beets returns them.

    Beets' loader has already normalised the stored values: NULL, a blob or
    text in a number column come back as a default or a string (see the
    "Beets integration" section of engineering/architecture.md). Validation
    catches values outside the model, and any change in the types Beets returns.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True, extra="ignore", from_attributes=True
    )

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


_Pairs = TypeAdapter(list[tuple[str, str]])
_Triples = TypeAdapter(list[tuple[str, str, str]])


@dataclass(frozen=True)
class _Schema:
    columns: frozenset[tuple[str, str]]
    """(table, column) for every table. Declared types are not compared."""
    indexes: frozenset[tuple[str, str]]
    """(index, table) for every index."""
    migrations: frozenset[tuple[str, str]]
    """(migration, table) for every data migration Beets has recorded."""

    def refusals(self, expected: _Schema) -> list[str]:
        """Why Beets would change this library on opening, or must not open it.

        Beets creates missing tables, columns and indexes, and runs unrecorded
        data migrations. A migration it does not know means a newer Beets wrote
        the library. Extra columns, tables and indexes, and different declared
        types, Beets leaves alone: libraries upgraded from older versions keep
        them, because SQLite cannot change a declared type and Beets never
        drops a column.
        """
        return [
            *_entries("missing column", expected.columns - self.columns),
            *_entries("missing index", expected.indexes - self.indexes),
            *_entries("unrecorded migration", expected.migrations - self.migrations),
            *_entries("unknown migration", self.migrations - expected.migrations),
        ]


def _entries(kind: str, entries: Set[tuple[str, str]]) -> list[str]:
    return [f"{kind} {'/'.join(entry)}" for entry in sorted(entries)]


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

    def __init__(self, items: Callable[[], Iterable[object]]) -> None:
        self._items: Callable[[], Iterable[object]] = items

    def tracks(self) -> list[Track]:
        """Every track in the library, ordered by id.

        Read through Beets' ``Item`` API. Raises :class:`InvalidTrackError` for
        the first item that is not a valid track; no partial data is returned.
        """
        tracks = [_to_track(item) for item in self._items()]
        return sorted(tracks, key=lambda track: track.id)


def _to_track(item: object) -> Track:
    try:
        return _BeetsItem.model_validate(item).to_track()
    except ValidationError as error:
        first = error.errors()[0]
        location = first["loc"]
        field = str(location[0]) if location else None
        raise InvalidTrackError(_item_id(item), field, first["msg"]) from error


def _item_id(item: object) -> int | None:
    """The item's id, or None if the id is itself invalid."""
    try:
        return _ItemId.model_validate(item).id
    except ValidationError:
        return None


@contextmanager
def open_library(path: Path) -> Generator[Library]:
    """Open the Beets library database at ``path`` for reading.

    The file is never modified or created. Raises
    :class:`LibraryNotFoundError` if it does not exist, and
    :class:`LibrarySchemaMismatchError` if Beets would change it on opening
    (it lacks tables, columns, indexes or data migrations of the pinned Beets
    version), or if a newer Beets version wrote it, and
    :class:`LibraryUnreadableError` for any other database error.
    """
    if not path.is_file():
        raise LibraryNotFoundError(path)
    # Checked before Beets sees the file, so Beets' schema setup and data
    # migrations never start.
    try:
        on_disk = _schema_on_disk(path)
    except sqlite3.DatabaseError as error:
        code = error.sqlite_errorcode & 0xFF
        if code == sqlite3.SQLITE_CANTOPEN:
            raise LibraryNotFoundError(path) from error
        if code == sqlite3.SQLITE_NOTADB:
            raise LibrarySchemaMismatchError(path, ["not an SQLite database"]) from error
        raise LibraryUnreadableError(path, str(error)) from error
    refusals = on_disk.refusals(_expected_schema())
    if refusals:
        raise LibrarySchemaMismatchError(path, refusals)

    beets_library = ScopedBeetsLibrary(path, read_only=True)
    try:
        yield Library(beets_library.all_items)
    finally:
        beets_library.close()
