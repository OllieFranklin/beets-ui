"""POST /api/import: an import that is not started, for its albums, its data
areas, its library, or another import. Each refusal is checked to write
nothing.
"""

import sqlite3
import threading
from contextlib import closing
from typing import override
lazy from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from beets_ui.app import create_app
from beets_ui.library import chosen_albums, importer, paths, relative_report
from beets_ui.locations import Locations
from tests.importing import (
    Areas,
    current,
    files,
    finish_as_is,
    import_as_is,
    link_dir,
    settle,
)
from tests.inbox_builder import InboxFile, build_inbox
from tests.permissions import read_only
from tests.seed import (
    DUMMY,
    PASTEL_BLUES,
    WHITE_ALBUM,
)

# Refusals: each is checked to write nothing.


def _assert_refused(
    areas: Areas, albums: list[str], status_code: int, body: dict[str, str]
) -> None:
    library = areas.library.read_bytes() if areas.library.exists() else None
    inbox = files(areas.inbox) if areas.inbox.is_dir() else None
    client = areas.client()

    response = client.post("/api/import", json={"albums": albums})

    assert response.status_code == status_code, response.text
    assert response.json() == body
    assert client.get("/api/import").json() is None
    assert (areas.library.read_bytes() if areas.library.exists() else None) == library
    assert (files(areas.inbox) if areas.inbox.is_dir() else None) == inbox
    assert not areas.music.is_dir() or files(areas.music) == {}


def test_an_import_of_no_albums_is_refused(areas: Areas) -> None:
    _assert_refused(
        areas,
        [],
        400,
        {"error": "no_albums_chosen", "message": "Choose at least one album to import."},
    )


def test_an_album_chosen_twice_is_refused(areas: Areas) -> None:
    _assert_refused(
        areas,
        [PASTEL_BLUES, DUMMY, PASTEL_BLUES],
        400,
        {
            "error": "album_repeated",
            "message": f"The album {PASTEL_BLUES!r} is chosen more than once.",
        },
    )


@pytest.mark.parametrize(
    "name",
    [
        "Missing",
        f"{PASTEL_BLUES}/cover.jpg",
        # Part of an album, which starts in the folder above.
        f"{WHITE_ALBUM}/CD1",
        # A folder above albums, which is none itself.
        ".",
        # A folder with no audio.
        "Scans",
        # A name that leads to an album, but isn't the one it is listed by.
        f"{PASTEL_BLUES}/",
        f"{PASTEL_BLUES}/../{DUMMY}",
        "..",
        "/inbox/album",
        "C:\\inbox\\album",
    ],
)
def test_a_folder_no_album_starts_in_is_refused_with_the_albums_chosen_beside_it(
    areas: Areas, name: str
) -> None:
    build_inbox(areas.inbox, [InboxFile("Scans/front.jpg", "not_audio")])

    _assert_refused(
        areas,
        [DUMMY, name],
        404,
        {
            "error": "album_not_in_inbox",
            "message": f"The inbox has no album that starts in a folder {name!r}.",
        },
    )


def test_a_folder_that_links_out_of_the_inbox_is_refused(areas: Areas, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    build_inbox(outside, [InboxFile("01 Secret.mp3", "mp3", title="Secret", artist="A", album="B")])
    link_dir(areas.inbox / "escape", outside)

    _assert_refused(
        areas,
        ["escape"],
        404,
        {
            "error": "album_not_in_inbox",
            "message": "The inbox has no album that starts in a folder 'escape'.",
        },
    )


def test_an_album_that_cannot_be_found_by_its_reported_name_is_refused(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    # As in test_api_inbox.py: what escaping a name that is not valid UTF-8
    # does to its report, which Windows can't make.
    def escaped(path: bytes, root: Path) -> str:
        return relative_report(path, root).replace(PASTEL_BLUES, "Caf\\xe9")

    monkeypatch.setattr(chosen_albums, "relative_report", escaped)
    monkeypatch.setattr(paths, "relative_report", escaped)

    _assert_refused(
        areas,
        ["Caf\\xe9"],
        400,
        {
            "error": "album_name_not_usable",
            "message": f"The folder {'Caf\\xe9'!r} has a name that is not valid text: rename it.",
        },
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

    response = client.post("/api/import", json={"albums": [PASTEL_BLUES]})

    assert response.status_code == 503
    assert response.json() == {
        "error": f"{area}_dir_not_configured",
        "message": f"No {area} directory is configured: set {variable}.",
    }
    assert areas.library.read_bytes() == library
    assert files(areas.music) == {}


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
        [PASTEL_BLUES],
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
        [PASTEL_BLUES],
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
        [PASTEL_BLUES],
        503,
        {
            "error": "library_schema_mismatch",
            "message": (
                "The library cannot be opened without Beets changing it: "
                "missing column items/comments"
            ),
        },
    )


# While an import runs.


def test_a_second_import_while_one_waits_is_refused(areas: Areas) -> None:
    client = areas.client()
    first = client.post("/api/import", json={"albums": [PASTEL_BLUES]})
    waiting = settle(client)

    second = client.post("/api/import", json={"albums": [DUMMY]})
    status = finish_as_is(client)

    assert first.status_code == 202
    assert waiting.status == "waiting"
    assert second.status_code == 409
    assert second.json() == {
        "error": "import_running",
        "message": "Another import is running. Wait until it has finished.",
    }
    assert status.status == "finished"
    assert [album.folders for album in status.albums] == [[PASTEL_BLUES]]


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
            [PASTEL_BLUES],
            503,
            {
                "error": "music_dir_not_writable",
                "message": "The music directory cannot be written to: imports copy files into it.",
            },
        )


_LIBRARY_NOT_WRITABLE = {
    "error": "library_not_writable",
    "message": "The library database, or the config directory that holds it, cannot be written to.",
}


def test_a_config_dir_that_cannot_be_written_is_refused(areas: Areas) -> None:
    """SQLite writes its journal next to the library."""
    with read_only(areas.config):
        with pytest.raises(PermissionError):
            (areas.config / "probe").write_text("", encoding="utf-8")
        _assert_refused(areas, [PASTEL_BLUES], 503, _LIBRARY_NOT_WRITABLE)


def test_a_library_that_cannot_be_written_is_refused(areas: Areas) -> None:
    areas.library.chmod(0o444)
    try:
        with pytest.raises(PermissionError):
            _ = areas.library.open("r+b")
        _assert_refused(areas, [PASTEL_BLUES], 503, _LIBRARY_NOT_WRITABLE)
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
        _ = client.post("/api/import", json={"albums": [PASTEL_BLUES]})
    monkeypatch.undo()

    after_failure = current(client)
    status = import_as_is(client, PASTEL_BLUES)

    assert after_failure is None
    assert status.status == "finished"
