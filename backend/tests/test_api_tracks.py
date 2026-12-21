"""GET /api/tracks: the library adapter as seen by API clients."""

import os
import platform
import sqlite3
import subprocess
from contextlib import closing, contextmanager
lazy from collections.abc import Generator
lazy from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from beets_ui.locations import Locations
from beets_ui.main import create_app
from tests.library_builder import TrackSpec, build_library

EXPECTED_TRACKS = [
    {"id": 1, "title": "Hey Jude", "artist": "The Beatles", "album": "Single", "length": 431.0},
    {"id": 2, "title": "Jóga", "artist": "Björk", "album": None, "length": 0.0},
]


def _client(
    config_dir: Path | None, *, music_dir: Path | None = None, inbox_dir: Path | None = None
) -> TestClient:
    locations = Locations(config_dir=config_dir, music_dir=music_dir, inbox_dir=inbox_dir)
    return TestClient(create_app(static_dir=None, locations=locations))


def _config_dir(tmp_path: Path) -> Path:
    """A config area holding a library built with Beets."""
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    build_library(
        config_dir / "library.db",
        [
            TrackSpec(title="Hey Jude", artist="The Beatles", album="Single", length=431.0),
            TrackSpec(title="Jóga", artist="Björk"),
        ],
    )
    return config_dir


def _tree(root: Path) -> list[Path]:
    return sorted(root.rglob("*"))


def test_returns_the_tracks_from_the_config_dir(tmp_path: Path) -> None:
    response = _client(_config_dir(tmp_path)).get("/api/tracks")

    assert response.status_code == 200
    assert response.json() == EXPECTED_TRACKS


def test_a_beets_config_file_in_the_config_dir_is_not_read(tmp_path: Path) -> None:
    """The config file's place is reserved; reading it is a later story."""
    config_dir = _config_dir(tmp_path)
    (config_dir / "config.yaml").write_text(
        "library: elsewhere.db\nplugins: [web\n", encoding="utf-8"
    )

    response = _client(config_dir).get("/api/tracks")

    assert response.status_code == 200
    assert response.json() == EXPECTED_TRACKS


def test_music_and_inbox_dirs_are_not_validated(tmp_path: Path) -> None:
    client = _client(
        _config_dir(tmp_path), music_dir=tmp_path / "no-music", inbox_dir=tmp_path / "no-inbox"
    )

    response = client.get("/api/tracks")

    assert response.status_code == 200
    assert not (tmp_path / "no-music").exists()
    assert not (tmp_path / "no-inbox").exists()


def test_no_config_dir_configured_is_503_and_health_is_unaffected() -> None:
    client = _client(None)

    tracks = client.get("/api/tracks")
    health = client.get("/api/health")

    assert tracks.status_code == 503
    assert tracks.json() == {
        "error": "config_dir_not_configured",
        "message": "No config directory is configured: set BEETS_UI_CONFIG_DIR.",
    }
    assert health.status_code == 200


def test_missing_config_dir_is_503_creates_nothing_and_hides_the_path(tmp_path: Path) -> None:
    before = _tree(tmp_path)

    response = _client(tmp_path / "mistyped" / "config").get("/api/tracks")

    assert response.status_code == 503
    assert response.json() == {
        "error": "config_dir_not_found",
        "message": "The config directory does not exist or is not an accessible directory.",
    }
    assert _tree(tmp_path) == before


def test_config_dir_that_is_a_file_is_503(tmp_path: Path) -> None:
    not_a_dir = tmp_path / "config"
    not_a_dir.write_text("", encoding="utf-8")

    response = _client(not_a_dir).get("/api/tracks")

    assert response.status_code == 503
    assert response.json()["error"] == "config_dir_not_found"


_ICACLS = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "icacls.exe")


@contextmanager
def _unreadable(directory: Path) -> Generator[None]:
    """Deny this process permission to list ``directory``, then restore it.

    As when a host folder is mounted without permissions for the container's
    user. Windows ignores POSIX modes, so there it adds a deny entry instead.
    """
    if platform.system() == "Windows":
        user = f"{os.environ['USERDOMAIN']}\\{os.environ['USERNAME']}"
        _ = subprocess.run(
            [_ICACLS, directory, "/deny", f"{user}:(RD)"], check=True, capture_output=True
        )
        try:
            yield
        finally:
            _ = subprocess.run(
                [_ICACLS, directory, "/remove:d", user], check=True, capture_output=True
            )
    else:
        directory.chmod(0)
        try:
            yield
        finally:
            directory.chmod(0o700)


def test_config_dir_that_cannot_be_read_is_503_not_library_missing(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)

    with _unreadable(config_dir):
        # Control: fails if permissions are not enforced, e.g. when run as root.
        with pytest.raises(PermissionError):
            _ = list(config_dir.iterdir())
        response = _client(config_dir).get("/api/tracks")

    assert response.status_code == 503
    assert response.json()["error"] == "config_dir_not_found"


def test_config_dir_without_a_library_is_503_and_creates_nothing(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()

    response = _client(config_dir).get("/api/tracks")

    assert response.status_code == 503
    assert response.json() == {
        "error": "library_not_found",
        "message": "The config directory has no library database (library.db).",
    }
    assert _tree(tmp_path) == [config_dir]


def test_library_locked_by_another_process_is_503(tmp_path: Path) -> None:
    """As during a long write by another process. Waits out SQLite's 5 s timeout."""
    config_dir = _config_dir(tmp_path)

    with closing(sqlite3.connect(config_dir / "library.db")) as conn:
        conn.execute("BEGIN EXCLUSIVE")
        response = _client(config_dir).get("/api/tracks")
        conn.rollback()

    assert response.status_code == 503
    assert response.json() == {
        "error": "library_unreadable",
        "message": "The library could not be read: database is locked",
    }


def test_library_beets_would_change_is_503(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    with closing(sqlite3.connect(config_dir / "library.db")) as conn:
        conn.execute("ALTER TABLE items DROP COLUMN comments")
        conn.commit()

    response = _client(config_dir).get("/api/tracks")

    assert response.status_code == 503
    assert response.json() == {
        "error": "library_schema_mismatch",
        "message": (
            "The library cannot be opened without Beets changing it: missing column items/comments"
        ),
    }


def test_invalid_data_is_500_naming_item_and_field_with_no_tracks(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    with closing(sqlite3.connect(config_dir / "library.db")) as conn:
        conn.execute("UPDATE items SET length = -1 WHERE id = 2")
        conn.commit()

    response = _client(config_dir).get("/api/tracks")

    assert response.status_code == 500
    assert response.json() == {
        "error": "invalid_library_data",
        "message": "Item 2 has an invalid 'length': Input should be greater than or equal to 0",
        "item_id": 2,
        "field": "length",
    }
