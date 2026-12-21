"""GET /api/tracks: the library adapter as seen by API clients."""

import sqlite3
from contextlib import closing
lazy from pathlib import Path

from fastapi.testclient import TestClient

from beets_ui.main import create_app
from tests.library_builder import TrackSpec, build_library


def _client(library_path: Path | None) -> TestClient:
    return TestClient(create_app(static_dir=None, library_path=library_path))


def _library(tmp_path: Path) -> Path:
    path = tmp_path / "library.db"
    build_library(
        path,
        [
            TrackSpec(title="Hey Jude", artist="The Beatles", album="Single", length=431.0),
            TrackSpec(title="Jóga", artist="Björk"),
        ],
    )
    return path


def test_returns_the_tracks(tmp_path: Path) -> None:
    response = _client(_library(tmp_path)).get("/api/tracks")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "title": "Hey Jude", "artist": "The Beatles", "album": "Single", "length": 431.0},
        {"id": 2, "title": "Jóga", "artist": "Björk", "album": None, "length": 0.0},
    ]


def test_no_library_configured_is_503_and_health_is_unaffected() -> None:
    client = _client(None)

    tracks = client.get("/api/tracks")
    health = client.get("/api/health")

    assert tracks.status_code == 503
    assert tracks.json()["error"] == "library_not_configured"
    assert health.status_code == 200


def test_missing_library_is_503_without_revealing_the_path(tmp_path: Path) -> None:
    response = _client(tmp_path / "library.db").get("/api/tracks")

    assert response.status_code == 503
    assert response.json() == {
        "error": "library_not_found",
        "message": "No library database exists at the configured path.",
    }


def test_library_locked_by_another_process_is_503(tmp_path: Path) -> None:
    """As during a long write by another process. Waits out SQLite's 5 s timeout."""
    path = _library(tmp_path)

    with closing(sqlite3.connect(path)) as conn:
        conn.execute("BEGIN EXCLUSIVE")
        response = _client(path).get("/api/tracks")
        conn.rollback()

    assert response.status_code == 503
    assert response.json() == {
        "error": "library_unreadable",
        "message": "The library could not be read: database is locked",
    }


def test_library_beets_would_change_is_503(tmp_path: Path) -> None:
    path = _library(tmp_path)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("ALTER TABLE items DROP COLUMN comments")
        conn.commit()

    response = _client(path).get("/api/tracks")

    assert response.status_code == 503
    assert response.json() == {
        "error": "library_schema_mismatch",
        "message": (
            "The library cannot be opened without Beets changing it: missing column items/comments"
        ),
    }


def test_invalid_data_is_500_naming_item_and_field_with_no_tracks(tmp_path: Path) -> None:
    path = _library(tmp_path)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("UPDATE items SET length = -1 WHERE id = 2")
        conn.commit()

    response = _client(path).get("/api/tracks")

    assert response.status_code == 500
    assert response.json() == {
        "error": "invalid_library_data",
        "message": "Item 2 has an invalid 'length': Input should be greater than or equal to 0",
        "item_id": 2,
        "field": "length",
    }
