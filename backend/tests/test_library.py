"""The Beets library adapter: opening without modifying, and strict reading."""

import hashlib
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from beets_ui.library import (
    InvalidTrackError,
    Library,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    open_library,
)
from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.models.tracks import Track
from tests.library_builder import TrackSpec, build_library


def _snapshot(folder: Path) -> dict[str, str]:
    """Every file in ``folder`` with a hash of its contents."""
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}


def _execute(database: Path, sql: str) -> None:
    with closing(sqlite3.connect(database)) as conn:
        conn.executescript(sql)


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
    ("change", "refusal"),
    [
        ("ALTER TABLE items DROP COLUMN comments", "missing column items/comments"),
        ("DROP INDEX idx_item_album_id", "missing index idx_item_album_id/items"),
        (
            "DELETE FROM migrations WHERE name = 'relative_path' AND table_name = 'items'",
            "unrecorded migration relative_path/items",
        ),
        ("DROP TABLE album_attributes", "missing column album_attributes/key"),
        (
            "INSERT INTO migrations (name, table_name) VALUES ('from_the_future', 'items')",
            "unknown migration from_the_future/items",
        ),
    ],
)
def test_a_library_beets_would_change_or_a_newer_beets_wrote_is_refused_unchanged(
    database: Path, change: str, refusal: str
) -> None:
    _execute(database, change)
    before = _snapshot(database.parent)

    with pytest.raises(LibrarySchemaMismatchError) as raised, open_library(database):
        pass

    assert refusal in raised.value.differences
    assert _snapshot(database.parent) == before


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(
            """
            ALTER TABLE items ADD COLUMN genre TEXT;
            ALTER TABLE items ADD COLUMN composer TEXT;
            ALTER TABLE items ADD COLUMN lyricist TEXT;
            ALTER TABLE items ADD COLUMN arranger TEXT;
            ALTER TABLE items ADD COLUMN remixer TEXT;
            ALTER TABLE albums ADD COLUMN genre TEXT;
            """,
            id="columns older Beets versions left behind",
        ),
        pytest.param(
            """
            ALTER TABLE items RENAME COLUMN r128_track_gain TO old_gain;
            ALTER TABLE items DROP COLUMN old_gain;
            ALTER TABLE items ADD COLUMN r128_track_gain INTEGER;
            """,
            id="declared type changed since an older Beets version",
        ),
        pytest.param("CREATE TABLE extra (x INTEGER)", id="extra table"),
        pytest.param("CREATE INDEX extra_index ON items (title)", id="extra index"),
    ],
)
def test_differences_beets_leaves_alone_are_accepted_and_not_changed(
    database: Path, change: str
) -> None:
    _execute(database, change)
    before = _snapshot(database.parent)

    assert [track.id for track in _read(database)] == [1, 2, 3]
    assert _snapshot(database.parent) == before


def test_a_library_that_disappears_before_beets_opens_it_is_reported_and_not_created(
    tmp_path: Path,
) -> None:
    """The file can be deleted between open_library's check and Beets opening it."""
    with pytest.raises(LibraryNotFoundError):
        ScopedBeetsLibrary(tmp_path / "library.db", mode="ro")

    assert list(tmp_path.iterdir()) == []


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
        ("UPDATE items SET length = -1 WHERE id = 2", "length"),
        ("UPDATE items SET length = 9e999 WHERE id = 2", "length"),
    ],
)
def test_values_beets_returns_outside_the_model_raise_an_error_naming_item_and_field(
    database: Path, change: str, field: str
) -> None:
    _execute(database, change)
    before = _snapshot(database.parent)

    with pytest.raises(InvalidTrackError) as raised:
        _read(database)

    assert (raised.value.item_id, raised.value.field) == (2, field)
    assert _snapshot(database.parent) == before


def test_an_invalid_id_is_reported_without_an_item_id() -> None:
    """For example, a Beets upgrade that returns ids of another type."""
    item = SimpleNamespace(id="7", title="Jóga", artist="Björk", album="", length=1.0)

    with pytest.raises(InvalidTrackError) as raised:
        Library(lambda: [item]).tracks()

    assert (raised.value.item_id, raised.value.field) == (None, "id")


def test_an_item_that_is_not_an_object_is_reported_without_a_field() -> None:
    with pytest.raises(InvalidTrackError) as raised:
        Library(lambda: [None]).tracks()

    assert (raised.value.item_id, raised.value.field) == (None, None)


_STORED = Track(id=2, title="Ðiếu Văn", artist="Björk", album=None, length=12.25)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("UPDATE items SET title = NULL WHERE id = 2", _STORED.model_copy(update={"title": None})),
        (
            "UPDATE items SET artist = NULL WHERE id = 2",
            _STORED.model_copy(update={"artist": None}),
        ),
        ("UPDATE items SET album = NULL WHERE id = 2", _STORED),
        (
            "UPDATE items SET title = x'00ff' WHERE id = 2",
            _STORED.model_copy(update={"title": "b'\\x00\\xff'"}),
        ),
        ("UPDATE items SET length = NULL WHERE id = 2", _STORED.model_copy(update={"length": 0.0})),
        (
            "UPDATE items SET length = 'long' WHERE id = 2",
            _STORED.model_copy(update={"length": 0.0}),
        ),
        (
            "INSERT INTO item_attributes (entity_id, key, value) VALUES (2, 'title', 'Shadow')",
            _STORED,
        ),
        (
            "INSERT INTO item_attributes (entity_id, key, value) VALUES (2, 'length', '1')",
            _STORED,
        ),
        (
            "INSERT INTO item_attributes (entity_id, key, value) VALUES (2, 'mood', 'calm')",
            _STORED,
        ),
    ],
)
def test_invalid_stored_values_read_as_beets_normalises_them(
    database: Path, change: str, expected: Track
) -> None:
    """Pins what the pinned Beets version does with values written straight to SQLite.

    A Beets upgrade that changes any of these fails here, so the change is seen.
    """
    _execute(database, change)

    assert _read(database)[1] == expected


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
