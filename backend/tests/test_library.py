"""The Beets library adapter: opening without modifying, and strict reading."""

import hashlib
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from beets_ui.library import (
    InvalidTrackError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    Track,
    open_library,
)
from tests.library_builder import TrackSpec, build_library


def _snapshot(folder: Path) -> dict[str, str]:
    """Every file in ``folder`` with a hash of its contents."""
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}


def _execute(database: Path, sql: str) -> None:
    with closing(sqlite3.connect(database)) as conn:
        conn.execute(sql)
        conn.commit()


def _read(database: Path) -> list[Track]:
    with open_library(database) as library:
        return library.tracks()


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "library.db"
    build_library(
        path,
        [
            TrackSpec(title="Hey Jude", artist="The Beatles", album="Single", length=431.0),
            TrackSpec(title="Ðiếu Văn", artist="Björk", album="", length=12.25),
            TrackSpec(title=""),
        ],
    )
    return path


def test_reads_tracks_with_missing_values_as_none(database: Path) -> None:
    assert _read(database) == [
        Track(id=1, title="Hey Jude", artist="The Beatles", album="Single", length=431.0),
        Track(id=2, title="Ðiếu Văn", artist="Björk", album=None, length=12.25),
        Track(id=3, title=None, artist=None, album=None, length=0.0),
    ]


def test_opening_and_reading_leaves_the_library_byte_for_byte_unchanged(database: Path) -> None:
    before = _snapshot(database.parent)

    _read(database)

    assert _snapshot(database.parent) == before


def test_missing_library_is_reported_and_not_created(tmp_path: Path) -> None:
    missing = tmp_path / "library.db"

    with pytest.raises(LibraryNotFoundError), open_library(missing):
        pass

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("change", "difference"),
    [
        ("ALTER TABLE items DROP COLUMN comments", "missing column items/comments/TEXT"),
        ("ALTER TABLE items ADD COLUMN mood TEXT", "unexpected column items/mood/TEXT"),
        ("ALTER TABLE albums ADD COLUMN mood TEXT", "unexpected column albums/mood/TEXT"),
        ("DROP INDEX idx_item_album_id", "missing index idx_item_album_id/items/album_id"),
        (
            "DELETE FROM migrations WHERE name = 'relative_path' AND table_name = 'items'",
            "missing migration relative_path/items",
        ),
        ("DROP TABLE album_attributes", "missing column album_attributes/key/TEXT"),
        ("CREATE TABLE extra (x INTEGER)", "unexpected column extra/x/INTEGER"),
    ],
)
def test_a_different_schema_is_refused_without_changing_the_file(
    database: Path, change: str, difference: str
) -> None:
    _execute(database, change)
    before = _snapshot(database.parent)

    with pytest.raises(LibrarySchemaMismatchError) as raised, open_library(database):
        pass

    assert difference in raised.value.differences
    assert _snapshot(database.parent) == before


def test_a_file_that_is_not_a_database_is_refused_without_changing_it(tmp_path: Path) -> None:
    not_a_database = tmp_path / "library.db"
    not_a_database.write_text("not a database", encoding="utf-8")
    before = _snapshot(tmp_path)

    with pytest.raises(LibrarySchemaMismatchError), open_library(not_a_database):
        pass

    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ("UPDATE items SET title = NULL WHERE id = 2", "title"),
        ("UPDATE items SET artist = NULL WHERE id = 2", "artist"),
        ("UPDATE items SET album = NULL WHERE id = 2", "album"),
        ("UPDATE items SET title = x'00ff' WHERE id = 2", "title"),
        ("UPDATE items SET length = NULL WHERE id = 2", "length"),
        ("UPDATE items SET length = 'long' WHERE id = 2", "length"),
        ("UPDATE items SET length = -1 WHERE id = 2", "length"),
        (
            "INSERT INTO item_attributes (entity_id, key, value) VALUES (2, 'title', 'Shadow')",
            "title",
        ),
        (
            "INSERT INTO item_attributes (entity_id, key, value) VALUES (2, 'length', '1')",
            "length",
        ),
    ],
)
def test_invalid_stored_values_raise_an_error_naming_item_and_field(
    database: Path, change: str, field: str
) -> None:
    _execute(database, change)
    before = _snapshot(database.parent)

    with pytest.raises(InvalidTrackError) as raised:
        _read(database)

    assert (raised.value.item_id, raised.value.field) == (2, field)
    assert _snapshot(database.parent) == before


def test_flexible_attributes_with_other_names_are_ignored(database: Path) -> None:
    _execute(
        database,
        "INSERT INTO item_attributes (entity_id, key, value) VALUES (2, 'mood', 'calm')",
    )

    assert [track.id for track in _read(database)] == [1, 2, 3]


_text = st.text(st.characters(exclude_categories=("Cs",)), max_size=30)
_tracks = st.lists(
    st.builds(
        TrackSpec,
        title=_text,
        artist=_text,
        album=_text,
        length=st.floats(min_value=0, allow_nan=False, allow_infinity=False),
    ),
    max_size=5,
)


@settings(deadline=None)
@given(tracks=_tracks)
def test_tracks_written_by_beets_are_read_back_unchanged(tracks: list[TrackSpec]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "library.db"
        ids = build_library(database, tracks)

        read = _read(database)

    assert read == [
        Track(
            id=item_id,
            title=track.title or None,
            artist=track.artist or None,
            album=track.album or None,
            length=track.length,
        )
        for item_id, track in zip(ids, tracks, strict=True)
    ]
