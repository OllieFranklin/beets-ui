"""POST and GET /api/import: importing inbox albums with their own tags."""

import hashlib
import os
import sqlite3
import sys
import threading
import time
from contextlib import closing
from dataclasses import dataclass
from typing import override
lazy from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
lazy from httpx2 import Response

from beets_ui.library import (
    ImportedAlbum,
    ImportStatus,
    LeftOutFile,
    SkippedAlbum,
    importer,
    report_path,
)
from beets_ui.locations import Locations
from beets_ui.main import create_app
from tests.inbox_builder import InboxFile, build_inbox
from tests.library_builder import TrackSpec, build_library
from tests.seed import AGAETIS_BYRJUN, DUMMY, INBOX_FILES, PASTEL_BLUES, WHITE_ALBUM
from tests.test_api_tracks import read_only

type _MaybeStatus = ImportStatus | None
_Status = TypeAdapter[_MaybeStatus](_MaybeStatus)

LIBRARY_TRACKS = [TrackSpec(title="Hey Jude", artist="The Beatles", album="Single", length=431.0)]


@dataclass(frozen=True)
class Areas:
    config: Path
    music: Path
    inbox: Path

    @property
    def library(self) -> Path:
        return self.config / "library.db"

    def client(self) -> TestClient:
        locations = Locations(config_dir=self.config, music_dir=self.music, inbox_dir=self.inbox)
        return TestClient(create_app(static_dir=None, locations=locations))


@pytest.fixture
def areas(tmp_path: Path) -> Areas:
    """A library with one track, an empty music area, and the demo inbox."""
    areas = Areas(config=tmp_path / "config", music=tmp_path / "music", inbox=tmp_path / "inbox")
    for folder in (areas.config, areas.music, areas.inbox):
        folder.mkdir()
    build_library(areas.library, LIBRARY_TRACKS)
    build_inbox(areas.inbox, INBOX_FILES)
    return areas


def _files(root: Path) -> dict[str, str]:
    """Every file and folder under ``root``, with a hash of each file's contents."""
    return {
        path.relative_to(root).as_posix(): (
            hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "folder"
        )
        for path in root.rglob("*")
    }


def _status(response: Response) -> ImportStatus | None:
    return _Status.validate_json(response.content)


def _wait(client: TestClient) -> ImportStatus:
    """The import's status once it is no longer running."""
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        status = _status(client.get("/api/import"))
        assert status is not None
        if status.status != "running":
            return status
        time.sleep(0.01)
    msg = "The import did not finish within 30 s"
    raise AssertionError(msg)


def _import(client: TestClient, folder: str) -> ImportStatus:
    response = client.post("/api/import", json={"folder": folder})
    assert response.status_code == 202, response.text
    return _wait(client)


def _tracks(client: TestClient) -> list[tuple[str, str, str]]:
    response = client.get("/api/tracks")
    assert response.status_code == 200, response.text
    tracks = TypeAdapter(list[dict[str, str | int | float | None]]).validate_json(response.content)
    return [(str(t["title"]), str(t["artist"]), str(t["album"])) for t in tracks]


def _link_dir(link: Path, target: Path) -> None:
    """A link to a folder. On Windows a junction: symlinks need a privilege there."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_there_is_no_import_until_one_is_started(areas: Areas) -> None:
    response = areas.client().get("/api/import")

    assert response.status_code == 200
    assert response.json() is None


def test_imports_an_album_of_flac_and_mp3_files_with_their_own_tags(areas: Areas) -> None:
    inbox_before = _files(areas.inbox)
    client = areas.client()

    response = client.post("/api/import", json={"folder": PASTEL_BLUES})
    status = _wait(client)

    assert response.status_code == 202
    assert _status(response) == _Status.validate_python(
        {"status": "running", "folder": PASTEL_BLUES, "albums": [], "left_out": []}
    )
    assert status.status == "finished"
    assert status.albums == [
        ImportedAlbum(
            result="imported",
            folders=[PASTEL_BLUES],
            album_id=1,
            track_count=2,
            left_out=[LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
        )
    ]
    assert _tracks(client) == [
        ("Hey Jude", "The Beatles", "Single"),
        ("Be My Husband", "Nina Simone", "Pastel Blues"),
        ("Nobody Knows You When You're Down and Out", "Nina Simone", "Pastel Blues"),
    ]
    # Copied at Beets' default path format, unchanged: an as-is import
    # writes no tags.
    music = _files(areas.music)
    assert music == {
        "Nina Simone": "folder",
        "Nina Simone/Pastel Blues": "folder",
        "Nina Simone/Pastel Blues/01 Be My Husband.flac": inbox_before[
            f"{PASTEL_BLUES}/01 Be My Husband.flac"
        ],
        "Nina Simone/Pastel Blues/02 Nobody Knows You When You're Down and Out.mp3": (
            inbox_before[f"{PASTEL_BLUES}/02 Nobody Knows You When You're Down and Out.mp3"]
        ),
    }
    assert _files(areas.inbox) == inbox_before


def test_each_album_beets_finds_in_a_folder_is_imported_and_reported(areas: Areas) -> None:
    inbox_before = _files(areas.inbox)
    client = areas.client()

    status = _import(client, ".")

    assert status.status == "finished"
    assert [(album.folders, album.result) for album in status.albums] == [
        ([PASTEL_BLUES], "imported"),
        ([DUMMY], "imported"),
        ([AGAETIS_BYRJUN], "imported"),
        # The discs' folders are one album.
        ([WHITE_ALBUM, f"{WHITE_ALBUM}/CD1", f"{WHITE_ALBUM}/CD2"], "imported"),
    ]
    assert [album.track_count for album in status.albums if album.result == "imported"] == [
        2,
        1,
        2,
        3,
    ]
    assert status.left_out == []
    tracks = _tracks(client)
    assert ("Starálfur", "Sigur Rós", "Ágætis byrjun") in tracks
    assert ("Birthday", "The Beatles", "The Beatles") in tracks
    assert len(tracks) == 1 + 8
    assert "Sigur Rós/Ágætis byrjun/02 Starálfur.mp3" in _files(areas.music)
    assert _files(areas.inbox) == inbox_before


def test_files_beets_would_write_into_the_inbox_are_left_out_and_reported(areas: Areas) -> None:
    """A file without an extension, and a WAV file holding MP3 audio (open
    question 16 in docs/design/import.md).
    """
    inbox_before = _files(areas.inbox)
    client = areas.client()

    status = _import(client, DUMMY)

    assert status.status == "finished"
    assert status.albums == [
        ImportedAlbum(
            result="imported",
            folders=[DUMMY],
            album_id=1,
            track_count=1,
            left_out=[
                LeftOutFile(path=f"{DUMMY}/02 Sour Times", reason="no_extension"),
                LeftOutFile(path=f"{DUMMY}/03 Strangers.wav", reason="mp3_in_wav"),
            ],
        )
    ]
    assert ("Mysterons", "Portishead", "Dummy") in _tracks(client)
    assert _files(areas.inbox) == inbox_before


def test_unreadable_audio_is_told_apart_from_files_that_are_not_audio(areas: Areas) -> None:
    album = areas.inbox / "Broken"
    build_inbox(album, [InboxFile("01 Fine.flac", "flac", title="Fine", artist="A", album="B")])
    (album / "02 Truncated.flac").write_bytes(b"fLaC\x00")
    (album / "notes.txt").write_text("Ripped by me", encoding="utf-8")

    status = _import(areas.client(), "Broken")

    assert [album.left_out for album in status.albums] == [
        [
            LeftOutFile(path="Broken/02 Truncated.flac", reason="unreadable"),
            LeftOutFile(path="Broken/notes.txt", reason="not_audio"),
        ]
    ]


def test_files_reached_through_a_link_out_of_the_inbox_are_left_out(
    areas: Areas, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    build_inbox(outside, [InboxFile("01 Secret.mp3", "mp3", title="Secret", artist="A", album="B")])
    _link_dir(areas.inbox / PASTEL_BLUES / "extras", outside)
    client = areas.client()

    status = _import(client, PASTEL_BLUES)

    assert status.status == "finished"
    assert [album.folders for album in status.albums] == [[PASTEL_BLUES]]
    # The link's folder holds no importable audio, so it is no album.
    assert status.left_out == [
        LeftOutFile(path=f"{PASTEL_BLUES}/extras/01 Secret.mp3", reason="outside_inbox")
    ]
    assert "Secret" not in [title for title, _, _ in _tracks(client)]


def test_an_album_already_in_the_library_is_skipped_as_a_duplicate(areas: Areas) -> None:
    client = areas.client()
    _ = _import(client, PASTEL_BLUES)
    tracks = _tracks(client)
    music = _files(areas.music)

    status = _import(client, PASTEL_BLUES)

    assert status.status == "finished"
    assert status.albums == [
        SkippedAlbum(
            result="skipped_duplicate",
            folders=[PASTEL_BLUES],
            left_out=[LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
        )
    ]
    assert _tracks(client) == tracks
    assert _files(areas.music) == music


def test_the_last_import_is_forgotten_on_restart(areas: Areas) -> None:
    _ = _import(areas.client(), PASTEL_BLUES)

    response = areas.client().get("/api/import")

    assert response.json() is None


def test_a_failure_is_reported_with_a_message_without_host_paths(areas: Areas) -> None:
    # A file where Beets must create the album artist's folder.
    (areas.music / "Nina Simone").write_text("", encoding="utf-8")
    client = areas.client()

    status = _import(client, PASTEL_BLUES)

    assert status.status == "failed"
    assert status.message == "FilesystemError"
    assert status.albums == []


# Refusals: each is checked to write nothing.


def _assert_refused(areas: Areas, folder: str, status_code: int, body: dict[str, str]) -> None:
    library = areas.library.read_bytes() if areas.library.exists() else None
    inbox = _files(areas.inbox) if areas.inbox.is_dir() else None
    client = areas.client()

    response = client.post("/api/import", json={"folder": folder})

    assert response.status_code == status_code, response.text
    assert response.json() == body
    assert client.get("/api/import").json() is None
    assert (areas.library.read_bytes() if areas.library.exists() else None) == library
    assert (_files(areas.inbox) if areas.inbox.is_dir() else None) == inbox
    assert not areas.music.is_dir() or _files(areas.music) == {}


@pytest.mark.parametrize(
    ("folder", "reason"),
    [
        ("/inbox/album", "it is an absolute path"),
        ("C:\\inbox\\album", "it is an absolute path"),
        ("\\\\server\\share\\album", "it is an absolute path"),
        ("..", "it contains '..'"),
        (f"{PASTEL_BLUES}/../{DUMMY}", "it contains '..'"),
        (f"{PASTEL_BLUES}\\..\\..", "it contains '..'"),
    ],
)
def test_a_folder_not_named_inside_the_inbox_is_refused(
    areas: Areas, folder: str, reason: str
) -> None:
    _assert_refused(
        areas,
        folder,
        400,
        {
            "error": "invalid_folder",
            "message": f"The folder must be inside the inbox, given relative to it: {reason}.",
        },
    )


def test_a_folder_that_links_out_of_the_inbox_is_refused(areas: Areas, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    build_inbox(outside, [InboxFile("01 Secret.mp3", "mp3", title="Secret", artist="A", album="B")])
    _link_dir(areas.inbox / "escape", outside)

    _assert_refused(
        areas,
        "escape",
        400,
        {
            "error": "invalid_folder",
            "message": "The folder must be inside the inbox, given relative to it: "
            + "it resolves to a folder outside the inbox.",
        },
    )


@pytest.mark.parametrize("folder", ["Missing", f"{PASTEL_BLUES}/cover.jpg"])
def test_a_folder_the_inbox_does_not_have_is_refused(areas: Areas, folder: str) -> None:
    _assert_refused(
        areas,
        folder,
        404,
        {"error": "folder_not_found", "message": f"The inbox has no folder {folder!r}."},
    )


@pytest.mark.parametrize(
    ("area", "variable"),
    [
        ("config", "BEETS_UI_CONFIG_DIR"),
        ("music", "BEETS_UI_MUSIC_DIR"),
        ("inbox", "BEETS_UI_INBOX_DIR"),
    ],
)
def test_an_area_that_is_not_configured_is_refused(areas: Areas, area: str, variable: str) -> None:
    library = areas.library.read_bytes()
    locations = Locations(
        config_dir=None if area == "config" else areas.config,
        music_dir=None if area == "music" else areas.music,
        inbox_dir=None if area == "inbox" else areas.inbox,
    )
    client = TestClient(create_app(static_dir=None, locations=locations))

    response = client.post("/api/import", json={"folder": PASTEL_BLUES})

    assert response.status_code == 503
    assert response.json() == {
        "error": f"{area}_dir_not_configured",
        "message": f"No {area} directory is configured: set {variable}.",
    }
    assert areas.library.read_bytes() == library
    assert _files(areas.music) == {}


@pytest.mark.parametrize("area", ["config", "music", "inbox"])
def test_an_area_that_does_not_exist_is_refused_and_not_created(
    areas: Areas, area: str, tmp_path: Path
) -> None:
    mistyped = tmp_path / "mistyped"

    _assert_refused(
        Areas(
            config=mistyped if area == "config" else areas.config,
            music=mistyped if area == "music" else areas.music,
            inbox=mistyped if area == "inbox" else areas.inbox,
        ),
        PASTEL_BLUES,
        503,
        {
            "error": f"{area}_dir_not_found",
            "message": f"The {area} directory does not exist or is not an accessible directory.",
        },
    )
    assert not mistyped.exists()


def test_a_missing_library_is_refused_and_not_created(areas: Areas) -> None:
    areas.library.unlink()

    _assert_refused(
        areas,
        PASTEL_BLUES,
        503,
        {
            "error": "library_not_found",
            "message": "The config directory has no library database (library.db).",
        },
    )
    assert not areas.library.exists()


def test_a_library_beets_would_change_is_refused(areas: Areas) -> None:
    """Only startup migrates; Beets would migrate it on opening for writing."""
    with closing(sqlite3.connect(areas.library)) as conn:
        conn.execute("ALTER TABLE items DROP COLUMN comments")
        conn.commit()

    _assert_refused(
        areas,
        PASTEL_BLUES,
        503,
        {
            "error": "library_schema_mismatch",
            "message": "The library cannot be opened without Beets changing it: "
            + "missing column items/comments",
        },
    )


# While an import runs. Another connection holding SQLite's write lock makes
# the import wait (up to SQLite's 5 s timeout) when it first writes, so it is
# known to be running. Readers are not blocked by that lock.


def test_a_second_import_while_one_runs_is_refused(areas: Areas) -> None:
    client = areas.client()
    with closing(sqlite3.connect(areas.library)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        first = client.post("/api/import", json={"folder": PASTEL_BLUES})
        second = client.post("/api/import", json={"folder": DUMMY})
        running = _status(client.get("/api/import"))
        writer.rollback()
    status = _wait(client)

    assert first.status_code == 202
    assert second.status_code == 409
    assert second.json() == {
        "error": "import_running",
        "message": "Another import is running. Wait until it has finished.",
    }
    assert running is not None
    assert running.status == "running"
    assert status.status == "finished"
    assert [album.folders for album in status.albums] == [[PASTEL_BLUES]]


def test_tracks_can_be_read_while_an_import_writes(areas: Areas) -> None:
    """Open question 5 in docs/design/import.md. Reads go on while the import
    waits to write, and while it writes; they show its tracks once it has
    finished.
    """
    client = areas.client()
    with closing(sqlite3.connect(areas.library)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        _ = client.post("/api/import", json={"folder": "."})
        while_waiting = _tracks(client)
        writer.rollback()
    statuses: list[ImportStatus | None] = []
    reads: list[int] = []
    while not statuses or (statuses[-1] is not None and statuses[-1].status == "running"):
        reads.append(client.get("/api/tracks").status_code)
        statuses.append(_status(client.get("/api/import")))
    after = _tracks(client)

    assert while_waiting == [("Hey Jude", "The Beatles", "Single")]
    assert set(reads) == {200}
    assert statuses[-1] is not None
    assert statuses[-1].status == "finished"
    assert len(after) == 1 + 8


def test_a_music_dir_that_cannot_be_written_is_refused(areas: Areas) -> None:
    """Beets adds an album before copying it, so the import would leave it
    half-imported.
    """
    with read_only(areas.music):
        # Control: fails if permissions are not enforced, e.g. when run as root.
        with pytest.raises(PermissionError):
            (areas.music / "probe").write_text("", encoding="utf-8")
        _assert_refused(
            areas,
            PASTEL_BLUES,
            503,
            {
                "error": "music_dir_not_writable",
                "message": "The music directory cannot be written to: imports copy files into it.",
            },
        )


_LIBRARY_NOT_WRITABLE = {
    "error": "library_not_writable",
    "message": "The library database, or the config directory that holds it, cannot be "
    + "written to.",
}


def test_a_config_dir_that_cannot_be_written_is_refused(areas: Areas) -> None:
    """SQLite writes its journal next to the library."""
    with read_only(areas.config):
        with pytest.raises(PermissionError):
            (areas.config / "probe").write_text("", encoding="utf-8")
        _assert_refused(areas, PASTEL_BLUES, 503, _LIBRARY_NOT_WRITABLE)


def test_a_library_that_cannot_be_written_is_refused(areas: Areas) -> None:
    areas.library.chmod(0o444)
    try:
        with pytest.raises(PermissionError):
            _ = areas.library.open("r+b")
        _assert_refused(areas, PASTEL_BLUES, 503, _LIBRARY_NOT_WRITABLE)
    finally:
        areas.library.chmod(0o644)


class _UnstartableThread(threading.Thread):
    @override
    def start(self) -> None:
        msg = "can't start new thread"
        raise RuntimeError(msg)


def test_an_import_whose_thread_cannot_start_does_not_block_the_next(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = areas.client()
    monkeypatch.setattr(importer, "Thread", _UnstartableThread)
    with pytest.raises(RuntimeError):
        _ = client.post("/api/import", json={"folder": PASTEL_BLUES})
    monkeypatch.undo()

    after_failure = _status(client.get("/api/import"))
    status = _import(client, PASTEL_BLUES)

    assert after_failure is None
    assert status.status == "finished"


def test_names_that_are_not_utf8_are_reported_escaped(tmp_path: Path) -> None:
    """Possible on Linux, where a name is bytes. Windows names are always text."""
    inbox = tmp_path / "inbox"
    sep = os.fsencode(os.sep)
    path = os.fsencode(inbox) + sep + b"Album" + sep + b"caf\xe9.jpg"

    reported = report_path(path, inbox)

    assert reported == "Album/caf\\xe9.jpg"
    assert LeftOutFile(path=reported, reason="not_audio").model_dump_json()
