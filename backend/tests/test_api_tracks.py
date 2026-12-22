"""GET /api/tracks: the library adapter as seen by API clients."""

import hashlib
import os
import platform
import sqlite3
import subprocess
from contextlib import AbstractContextManager, closing, contextmanager
lazy from collections.abc import Generator
lazy from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from beets_ui.locations import Locations
from beets_ui.main import LibraryUnavailable, create_app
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


def _snapshot(folder: Path) -> dict[str, str]:
    """Every file in ``folder`` with a hash of its contents."""
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}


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
def _denied(directory: Path, *, windows_rights: str, posix_mode: int) -> Generator[None]:
    """Deny this process some access to ``directory``, then restore it.

    As when a host folder is mounted without permissions for the container's
    user. Windows ignores POSIX modes, so there it adds a deny entry instead.
    """
    if platform.system() == "Windows":
        user = f"{os.environ['USERDOMAIN']}\\{os.environ['USERNAME']}"
        _ = subprocess.run(
            [_ICACLS, directory, "/deny", f"{user}:{windows_rights}"],
            check=True,
            capture_output=True,
        )
        try:
            yield
        finally:
            _ = subprocess.run(
                [_ICACLS, directory, "/remove:d", user], check=True, capture_output=True
            )
    else:
        directory.chmod(posix_mode)
        try:
            yield
        finally:
            directory.chmod(0o700)


def _unreadable(directory: Path) -> AbstractContextManager[None]:
    """Deny this process permission to list ``directory``."""
    return _denied(directory, windows_rights="(RD)", posix_mode=0)


def read_only(directory: Path) -> AbstractContextManager[None]:
    """Deny this process permission to create files in ``directory``.

    Also used by test_api_import.py.
    """
    return _denied(directory, windows_rights="(WD,AD)", posix_mode=0o500)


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


# Migration on startup. `with _client(...)` starts the app's lifespan, which
# runs the startup step; the tests above never start it, so they never migrate.


def _make_older(database: Path) -> None:
    """Make a library look written by an older Beets: a column and a migration missing."""
    with closing(sqlite3.connect(database)) as conn:
        conn.executescript(
            """
            ALTER TABLE items DROP COLUMN genres;
            DELETE FROM migrations WHERE name = 'multi_genre_field' AND table_name = 'items';
            """
        )


def _dump(database: Path) -> list[str]:
    """The database's contents as SQL. A backup made with SQLite's backup API
    has the same contents, but not the same bytes: it rewrites the header's
    change counter.
    """
    with closing(sqlite3.connect(f"{database.absolute().as_uri()}?mode=ro", uri=True)) as conn:
        return list(conn.iterdump())


def _backups(config_dir: Path) -> list[Path]:
    return sorted(config_dir.glob("library.db.*.bak"))


def test_startup_migrates_an_older_library_after_backing_it_up(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    config_dir = _config_dir(tmp_path)
    database = config_dir / "library.db"
    _make_older(database)
    original = _dump(database)

    with _client(config_dir) as client:
        response = client.get("/api/tracks")

    assert "split genres only on its default separators" in caplog.text

    assert response.status_code == 200
    assert response.json() == EXPECTED_TRACKS
    [backup] = _backups(config_dir)
    assert backup.name.endswith(".before-beets-2.15.0.bak")
    assert _dump(backup) == original
    assert _dump(database) != original


def test_startup_leaves_a_current_library_untouched(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    before = _snapshot(config_dir)

    with _client(config_dir) as client:
        response = client.get("/api/tracks")

    assert response.status_code == 200
    assert _snapshot(config_dir) == before


def test_startup_leaves_a_library_from_a_newer_beets_untouched(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    with closing(sqlite3.connect(config_dir / "library.db")) as conn:
        conn.executescript(
            """
            INSERT INTO migrations (name, table_name) VALUES ('from_the_future', 'items');
            ALTER TABLE items DROP COLUMN genres;
            """
        )
    before = _snapshot(config_dir)

    with _client(config_dir) as client:
        response = client.get("/api/tracks")

    assert response.status_code == 503
    assert response.json() == {
        "error": "library_newer_than_beets",
        "message": (
            "A newer Beets version wrote the library, so it is neither read nor migrated: "
            "unknown migration from_the_future/items"
        ),
    }
    assert _snapshot(config_dir) == before


def test_startup_does_not_migrate_when_the_backup_cannot_be_written(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    _make_older(config_dir / "library.db")
    before = _snapshot(config_dir)

    with read_only(config_dir):
        # Control: fails if permissions are not enforced, e.g. when run as root.
        with pytest.raises(PermissionError):
            (config_dir / "probe").touch()
        with _client(config_dir) as client:
            health = client.get("/api/health")
            response = client.get("/api/tracks")

    assert health.status_code == 200
    assert response.status_code == 503
    body = LibraryUnavailable.model_validate(response.json())
    assert body.error == "library_backup_failed"
    assert body.message.startswith(
        "The library needs migrating but could not be backed up, so it was not changed: "
    )
    assert str(tmp_path) not in body.message
    assert _snapshot(config_dir) == before


def test_a_failed_migration_is_503_and_keeps_the_backup(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    database = config_dir / "library.db"
    _make_older(database)
    original = _dump(database)

    # Another connection holds the write lock, so Beets cannot migrate (it
    # gives up after SQLite's 5 s timeout). Reading, and so the backup, works.
    with closing(sqlite3.connect(database, isolation_level=None)) as writer:
        _ = writer.execute("BEGIN IMMEDIATE")
        with _client(config_dir) as client:
            health = client.get("/api/health")
            response = client.get("/api/tracks")
        writer.rollback()

    assert health.status_code == 200
    assert response.status_code == 503
    [backup] = _backups(config_dir)
    assert response.json() == {
        "error": "library_migration_failed",
        "message": (
            "Migrating the library failed: database is locked. The backup taken before "
            f"migrating is in the config directory: {backup.name}"
        ),
    }
    assert _dump(backup) == original


def test_an_unexpected_migrations_table_does_not_stop_the_app_starting(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    with closing(sqlite3.connect(config_dir / "library.db")) as conn:
        conn.executescript(
            """
            DROP TABLE migrations;
            CREATE TABLE migrations (name TEXT, table_name TEXT);
            INSERT INTO migrations VALUES (NULL, 'items');
            """
        )
    before = _snapshot(config_dir)

    with _client(config_dir) as client:
        health = client.get("/api/health")
        response = client.get("/api/tracks")

    assert health.status_code == 200
    assert response.status_code == 503
    assert response.json() == {
        "error": "library_unreadable",
        "message": (
            "The library could not be read: its schema or migrations table has unexpected contents"
        ),
    }
    assert _snapshot(config_dir) == before


def _forget_relative_path_migration(database: Path, item_path: bytes) -> None:
    """As in a library from a Beets that stored absolute paths."""
    with closing(sqlite3.connect(database)) as conn:
        _ = conn.execute("UPDATE items SET path = ? WHERE id = 1", (item_path,))
        _ = conn.execute("DELETE FROM migrations WHERE name = 'relative_path'")
        conn.commit()


def test_startup_refuses_to_make_absolute_paths_relative_without_a_music_dir(
    tmp_path: Path,
) -> None:
    config_dir = _config_dir(tmp_path)
    absolute = os.fsencode(tmp_path / "music" / "Hey Jude.mp3")
    _forget_relative_path_migration(config_dir / "library.db", absolute)
    before = _snapshot(config_dir)

    with _client(config_dir) as client:
        response = client.get("/api/tracks")

    assert response.status_code == 503
    assert response.json() == {
        "error": "library_migration_unsupported",
        "message": (
            "The library needs a migration that beets-ui cannot run yet, so it was not "
            "changed: items/path holds absolute paths, which Beets' relative_path "
            "migration needs the music folder to convert"
        ),
    }
    assert _snapshot(config_dir) == before


def test_startup_runs_the_path_migration_when_no_path_is_absolute(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    _forget_relative_path_migration(config_dir / "library.db", b"Hey Jude.mp3")

    with _client(config_dir) as client:
        response = client.get("/api/tracks")

    assert response.status_code == 200
    assert len(_backups(config_dir)) == 1
