"""POST /api/library: creating a library on a new install, and refusing to
when the data areas look like a mistyped mount.
"""

import errno
import os
import threading
lazy from collections.abc import Callable
lazy from pathlib import Path

import pytest
from fastapi.testclient import TestClient
lazy from httpx2 import Response

from beets_ui.app import create_app
from beets_ui.library import creation
from beets_ui.locations import Locations
from tests.importing import Areas, files, import_as_is, tracks
from tests.inbox_builder import build_inbox
from tests.library_builder import TrackSpec, build_library
from tests.permissions import read_only, unreadable
from tests.seed import INBOX_FILES, PASTEL_BLUES


@pytest.fixture
def areas(tmp_path: Path) -> Areas:
    """An empty config area, an empty music area, and the demo inbox."""
    areas = Areas(config=tmp_path / "config", music=tmp_path / "music", inbox=tmp_path / "inbox")
    for folder in (areas.config, areas.music, areas.inbox):
        folder.mkdir()
    build_inbox(areas.inbox, INBOX_FILES)
    return areas


def _create(client: TestClient, root: Path) -> Response:
    """POST /api/library, checking that no message names a host path."""
    response = client.post("/api/library", json={})
    assert str(root) not in response.text
    assert root.name not in response.text
    return response


def _client(config: Path | None, music: Path | None) -> TestClient:
    locations = Locations(config_dir=config, music_dir=music, inbox_dir=None)
    return TestClient(create_app(static_dir=None, locations=locations))


def test_creates_an_empty_library_that_can_be_read_and_imported_into(areas: Areas) -> None:
    client = areas.client()

    response = _create(client, areas.config.parent)

    assert response.status_code == 201
    assert response.json() == {"beets_version": "2.15.0"}
    assert list(files(areas.config)) == ["library.db"]
    assert files(areas.music) == {}
    assert tracks(client) == []
    status = import_as_is(client, PASTEL_BLUES)
    assert status.status == "finished"
    assert len(tracks(client)) > 0


def test_a_restart_after_creating_migrates_nothing_and_takes_no_backup(areas: Areas) -> None:
    assert _create(areas.client(), areas.config.parent).status_code == 201
    created = areas.library.read_bytes()

    # Entering the client runs the app's startup, which migrates if needed.
    with areas.client() as restarted:
        response = restarted.get("/api/tracks")

    assert response.status_code == 200
    assert response.json() == []
    assert list(files(areas.config)) == ["library.db"]
    assert areas.library.read_bytes() == created


def test_an_existing_library_is_refused_and_left_unchanged(areas: Areas) -> None:
    build_library(areas.library, [TrackSpec(title="Hey Jude")])
    before = files(areas.config)

    response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 409
    assert response.json() == {
        "error": "library_exists",
        "message": "The config directory already has a library database.",
    }
    assert files(areas.config) == before


@pytest.mark.parametrize(
    "music_file",
    ["Artist/Album/01 Track.flac", "loose.mp3", "Artist/cover.jpg"],
)
def test_a_music_dir_holding_a_file_is_refused(areas: Areas, music_file: str) -> None:
    path = areas.music / music_file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"music")
    before = files(areas.music)

    response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 409
    assert response.json() == {
        "error": "music_dir_not_empty",
        "message": (
            "The music directory already holds files, so this isn't a new install: "
            "the config directory may be mounted in the wrong place."
        ),
    }
    assert files(areas.config) == {}
    assert files(areas.music) == before


def test_a_music_dir_holding_only_hidden_files_and_empty_folders_is_accepted(
    areas: Areas,
) -> None:
    (areas.music / ".DS_Store").write_bytes(b"finder")
    (areas.music / ".snapshot" / "daily").mkdir(parents=True)
    (areas.music / ".snapshot" / "daily" / "01 Track.flac").write_bytes(b"music")
    (areas.music / "Artist" / "Album").mkdir(parents=True)
    (areas.music / "Artist" / ".cover.jpg").write_bytes(b"hidden")
    before = files(areas.music)

    response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 201
    assert files(areas.music) == before


@pytest.mark.parametrize("folder", ["$RECYCLE.BIN", "System Volume Information"])
def test_a_new_disk_s_file_system_folders_at_the_top_are_ignored(areas: Areas, folder: str) -> None:
    """They hold the file system's own files, never music."""
    (areas.music / folder).mkdir()
    (areas.music / folder / "desktop.ini").write_bytes(b"system")

    response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 201


def test_an_unlistable_lost_and_found_at_the_top_is_ignored(areas: Areas) -> None:
    """A new ext4 disk's lost+found is root's, mode 0700: it is never listed."""
    lost_and_found = areas.music / "lost+found"
    lost_and_found.mkdir()

    with unreadable(lost_and_found):
        # Control: fails if permissions are not enforced, e.g. when run as root.
        with pytest.raises(PermissionError):
            _ = list(lost_and_found.iterdir())
        response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 201


@pytest.mark.parametrize(
    "music_file", ["Artist/lost+found/01 Track.flac", "Artist/$RECYCLE.BIN/02 Track.flac"]
)
def test_file_system_folder_names_count_below_the_top(areas: Areas, music_file: str) -> None:
    path = areas.music / music_file
    path.parent.mkdir(parents=True)
    path.write_bytes(b"music")

    response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 409
    assert response.json()["error"] == "music_dir_not_empty"


def test_a_folder_that_cannot_be_listed_counts_as_holding_files(areas: Areas) -> None:
    hidden_from_us = areas.music / "Artist"
    hidden_from_us.mkdir()

    with unreadable(hidden_from_us):
        with pytest.raises(PermissionError):
            _ = list(hidden_from_us.iterdir())
        response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 409
    assert response.json()["error"] == "music_dir_not_empty"


@pytest.mark.parametrize(
    ("area", "variable"), [("config", "BEETS_UI_CONFIG_DIR"), ("music", "BEETS_UI_MUSIC_DIR")]
)
def test_an_area_that_is_not_configured_is_refused(areas: Areas, area: str, variable: str) -> None:
    client = _client(
        None if area == "config" else areas.config, None if area == "music" else areas.music
    )

    response = _create(client, areas.config.parent)

    assert response.status_code == 503
    assert response.json() == {
        "error": f"{area}_dir_not_configured",
        "message": f"No {area} directory is configured: set {variable}.",
    }
    assert files(areas.config) == {}


@pytest.mark.parametrize("area", ["config", "music"])
def test_an_area_that_does_not_exist_is_refused_and_not_created(
    areas: Areas, area: str, tmp_path: Path
) -> None:
    mistyped = tmp_path / "mistyped"
    client = _client(
        mistyped if area == "config" else areas.config,
        mistyped if area == "music" else areas.music,
    )

    response = _create(client, tmp_path)

    assert response.status_code == 503
    assert response.json() == {
        "error": f"{area}_dir_not_found",
        "message": f"The {area} directory does not exist or is not an accessible directory.",
    }
    assert not mistyped.exists()
    assert files(areas.config) == {}


def test_a_config_dir_that_cannot_be_written_is_refused(areas: Areas) -> None:
    with read_only(areas.config):
        # Control: fails if permissions are not enforced, e.g. when run as root.
        with pytest.raises(PermissionError):
            (areas.config / "probe").write_text("", encoding="utf-8")
        response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 503
    assert response.json() == {
        "error": "config_dir_not_writable",
        "message": "The config directory cannot be written to: the library is created in it.",
    }
    assert files(areas.config) == {}


def test_a_music_dir_that_cannot_be_written_is_refused(areas: Areas) -> None:
    with read_only(areas.music):
        with pytest.raises(PermissionError):
            (areas.music / "probe").write_text("", encoding="utf-8")
        response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 503
    assert response.json() == {
        "error": "music_dir_not_writable",
        "message": "The music directory cannot be written to: imports copy files into it.",
    }
    assert files(areas.config) == {}


def test_two_requests_at_once_create_one_library(areas: Areas) -> None:
    client = areas.client()
    start = threading.Barrier(2)
    statuses: list[int] = []

    def create() -> None:
        _ = start.wait()
        statuses.append(_create(client, areas.config.parent).status_code)

    threads = [threading.Thread(target=create) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(statuses) == [201, 409]
    assert list(files(areas.config)) == ["library.db"]


def test_a_library_that_appears_while_building_is_kept_and_reported(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As when another request links its library first: the link never replaces it."""
    link = os.link

    def link_after_another_request(source: Path, destination: Path) -> None:
        destination.write_bytes(b"the other request's library")
        link(source, destination)

    monkeypatch.setattr(os, "link", link_after_another_request)

    response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 409
    assert response.json()["error"] == "library_exists"
    assert areas.library.read_bytes() == b"the other request's library"
    assert list(files(areas.config)) == ["library.db"]


def _failing(error: Exception) -> Callable[..., None]:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise error

    return fail


@pytest.mark.parametrize(
    ("target", "error", "reason"),
    [
        (
            "beets",
            RuntimeError("Beets failed at /srv/host/config"),
            "RuntimeError",
        ),
        (
            "link",
            OSError(errno.EPERM, "Operation not permitted", "/srv/host/config/library.db"),
            "Operation not permitted",
        ),
    ],
)
def test_a_failure_leaves_no_file_and_names_no_host_path(
    areas: Areas, monkeypatch: pytest.MonkeyPatch, target: str, error: Exception, reason: str
) -> None:
    if target == "beets":
        monkeypatch.setattr(creation, "ScopedBeetsLibrary", _failing(error))
    else:
        monkeypatch.setattr(os, "link", _failing(error))

    response = _create(areas.client(), areas.config.parent)

    assert response.status_code == 500
    assert response.json() == {
        "error": "library_creation_failed",
        "message": f"The library could not be created: {reason}",
    }
    assert "/srv/host" not in response.text
    assert files(areas.config) == {}


@pytest.mark.parametrize("body", [{"force": True}, [], None])
def test_the_request_takes_only_an_empty_object(areas: Areas, body: object) -> None:
    response = areas.client().post("/api/library", json=body)

    assert response.status_code == 422
    assert files(areas.config) == {}
