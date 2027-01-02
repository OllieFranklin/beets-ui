"""POST and GET /api/import: importing inbox albums, answered with their own
tags, and what each import reports. Refusals to start one are in
test_api_import_refusals.py, looking albums up and the other answers in
test_api_import_answers.py, and cleaning up after an interrupted import in
test_import_recovery.py.
"""

import hashlib
import os
import sqlite3
from contextlib import closing
lazy from pathlib import Path

from beets_ui.library import relative_report
from beets_ui.models.import_results import ImportedAlbum
from beets_ui.models.imports import ImportFailed, ImportStatus
from beets_ui.models.left_out import LeftOutFile
from tests.importing import (
    LIBRARY_AS_READ,
    Areas,
    answer,
    current,
    files,
    finish_as_is,
    import_as_is,
    link_dir,
    settle,
    start_import,
    tracks,
)
from tests.inbox_builder import InboxFile, build_inbox
from tests.seed import (
    AGAETIS_BYRJUN,
    ARKHON,
    COLOSSAL_YOUTH,
    CONATUS,
    DEDICATION,
    DUMMY,
    LOADED,
    MEZZANINE,
    OKOVI,
    PAINFUL,
    PASTEL_BLUES,
    SIMPLE_THINGS,
    STRIDULUM,
    TAIGA,
    ULTRA,
    VERSIONS,
    WHITE_ALBUM,
)


def test_there_is_no_import_until_one_is_started(areas: Areas) -> None:
    response = areas.client().get("/api/import")

    assert response.status_code == 200
    assert response.json() is None


def test_imports_an_album_of_flac_and_mp3_files_with_their_own_tags(areas: Areas) -> None:
    inbox_before = files(areas.inbox)
    client = areas.client()

    response = client.post("/api/import", json={"albums": [PASTEL_BLUES]})
    status = finish_as_is(client)

    assert response.status_code == 202
    assert response.json() == {
        "status": "running",
        "chosen": [PASTEL_BLUES],
        "albums": [],
        "left_out": [],
        "looking_up": None,
        "editing": None,
        "saving": None,
    }
    assert status.status == "finished"
    assert status.albums == [
        ImportedAlbum(
            result="imported",
            folders=[PASTEL_BLUES],
            tags="own",
            edited=False,
            album_id=1,
            track_count=2,
            duplicates=None,
            left_out=[LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
        )
    ]
    assert tracks(client) == [
        ("Hey Jude", "The Beatles", "Single"),
        ("Be My Husband", "Nina Simone", "Pastel Blues"),
        ("Nobody Knows You When You're Down and Out", "Nina Simone", "Pastel Blues"),
    ]
    # Copied at Beets' default path format, unchanged: an as-is import
    # writes no tags.
    music = files(areas.music)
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
    assert files(areas.inbox) == inbox_before


def test_each_album_beets_finds_in_a_folder_is_imported_and_reported(areas: Areas) -> None:
    inbox_before = files(areas.inbox)
    client = areas.client()

    status = import_as_is(client, ".")

    assert status.status == "finished"
    assert [(album.folders, album.result) for album in status.albums] == [
        ([MEZZANINE], "imported"),
        ([PASTEL_BLUES], "imported"),
        ([DUMMY], "imported"),
        ([AGAETIS_BYRJUN], "imported"),
        # The discs' folders are one album.
        ([WHITE_ALBUM, f"{WHITE_ALBUM}/CD1", f"{WHITE_ALBUM}/CD2"], "imported"),
        ([LOADED], "imported"),
        ([PAINFUL], "imported"),
        ([COLOSSAL_YOUTH], "imported"),
        ([SIMPLE_THINGS], "imported"),
        ([ARKHON], "imported"),
        ([CONATUS], "imported"),
        ([OKOVI], "imported"),
        ([STRIDULUM], "imported"),
        ([TAIGA], "imported"),
        ([VERSIONS], "imported"),
        ([DEDICATION], "imported"),
        ([ULTRA], "imported"),
    ]
    assert [album.track_count for album in status.albums if album.result == "imported"] == [
        2,
        2,
        1,
        2,
        3,
        2,
        2,
        2,
        2,
        2,
        2,
        2,
        2,
        2,
        2,
        2,
        2,
    ]
    assert status.left_out == []
    tracks_read = tracks(client)
    assert ("Starálfur", "Sigur Rós", "Ágætis byrjun") in tracks_read
    assert ("Birthday", "The Beatles", "The Beatles") in tracks_read
    assert len(tracks_read) == 1 + 34
    assert "Sigur Rós/Ágætis byrjun/02 Starálfur.mp3" in files(areas.music)
    assert files(areas.inbox) == inbox_before


def test_files_beets_would_write_into_the_inbox_are_left_out_and_reported(areas: Areas) -> None:
    """A file without an extension, and a WAV file holding MP3 audio (open
    question 16 in docs/design/import.md).
    """
    inbox_before = files(areas.inbox)
    client = areas.client()

    status = import_as_is(client, DUMMY)

    assert status.status == "finished"
    assert status.albums == [
        ImportedAlbum(
            result="imported",
            folders=[DUMMY],
            tags="own",
            edited=False,
            album_id=1,
            track_count=1,
            duplicates=None,
            left_out=[
                LeftOutFile(path=f"{DUMMY}/02 Sour Times", reason="no_extension"),
                LeftOutFile(path=f"{DUMMY}/03 Strangers.wav", reason="mp3_in_wav"),
            ],
        )
    ]
    assert ("Mysterons", "Portishead", "Dummy") in tracks(client)
    assert files(areas.inbox) == inbox_before


def test_unreadable_audio_is_told_apart_from_files_that_are_not_audio(areas: Areas) -> None:
    album = areas.inbox / "Broken"
    build_inbox(album, [InboxFile("01 Fine.flac", "flac", title="Fine", artist="A", album="B")])
    (album / "02 Truncated.flac").write_bytes(b"fLaC\x00")
    (album / "notes.txt").write_text("Ripped by me", encoding="utf-8")

    status = import_as_is(areas.client(), "Broken")

    assert status.status == "finished"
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
    link_dir(areas.inbox / PASTEL_BLUES / "extras", outside)
    client = areas.client()

    status = import_as_is(client, PASTEL_BLUES)

    assert status.status == "finished"
    assert [album.folders for album in status.albums] == [[PASTEL_BLUES]]
    # The link's folder holds no importable audio, so it is no album.
    assert status.left_out == [
        LeftOutFile(path=f"{PASTEL_BLUES}/extras/01 Secret.mp3", reason="outside_inbox")
    ]
    assert "Secret" not in [title for title, _, _ in tracks(client)]


def test_the_last_import_is_forgotten_on_restart(areas: Areas) -> None:
    _ = import_as_is(areas.client(), PASTEL_BLUES)

    response = areas.client().get("/api/import")

    assert response.json() is None


def test_a_failure_is_reported_with_a_message_without_host_paths(areas: Areas) -> None:
    # A file where Beets must create the album artist's folder.
    (areas.music / "Nina Simone").write_text("", encoding="utf-8")
    client = areas.client()

    status = import_as_is(client, PASTEL_BLUES)

    assert isinstance(status, ImportFailed)
    assert status.message == "FilesystemError"
    assert status.albums == []
    # Beets had added the album before copying failed: it is cleaned up.
    assert status.interrupted is not None
    assert status.interrupted.cleanup == "done"
    assert tracks(client) == LIBRARY_AS_READ
    assert files(areas.music) == {"Nina Simone": hashlib.sha256(b"").hexdigest()}


# Another connection holding SQLite's write lock makes the import wait (up to
# the lock timeout, 5 s) when it first writes, after an album is answered.
# Readers are not blocked by that lock.


def test_tracks_can_be_read_while_an_import_writes(areas: Areas) -> None:
    """Open question 5 in docs/design/import.md. Reads go on while the import
    waits to write, and while it writes; they show its tracks once it has
    finished.
    """
    client = areas.client()
    start_import(client, ".")
    first = settle(client)
    assert first.status == "waiting"
    with closing(sqlite3.connect(areas.library)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        _ = answer(client, {"action": "as_is", "album": first.question.album, "revision": 1})
        while_waiting = tracks(client)
        writer.rollback()
    statuses: list[ImportStatus | None] = []
    reads: list[int] = []
    while not statuses or (
        statuses[-1] is not None and statuses[-1].status in ("running", "waiting", "reviewing")
    ):
        reads.append(client.get("/api/tracks").status_code)
        statuses.append(current(client))
        last = statuses[-1]
        if last is not None and last.status == "waiting":
            _ = answer(client, {"action": "as_is", "album": last.question.album, "revision": 1})
        if last is not None and last.status == "reviewing":
            _ = answer(client, {"action": "keep", "album": last.review.album})
    after = tracks(client)

    assert while_waiting == [("Hey Jude", "The Beatles", "Single")]
    assert set(reads) == {200}
    assert statuses[-1] is not None
    assert statuses[-1].status == "finished"
    assert len(after) == 1 + 34


def test_names_that_are_not_utf8_are_reported_escaped(tmp_path: Path) -> None:
    """Possible on Linux, where a name is bytes. Windows names are always text."""
    inbox = tmp_path / "inbox"
    sep = os.fsencode(os.sep)
    path = os.fsencode(inbox) + sep + b"Album" + sep + b"caf\xe9.jpg"

    reported = relative_report(path, inbox)

    assert reported == "Album/caf\\xe9.jpg"
    assert LeftOutFile(path=reported, reason="not_audio").model_dump_json()
