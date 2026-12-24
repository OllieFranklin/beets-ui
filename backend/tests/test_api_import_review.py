"""The review of each album an import saves: every tag before and now, kept
or removed by the answer, and stopping or restarting while it waits. Refusals
of review answers are in test_api_import_answer_refusals.py. Each test runs
the app's lifespan (``with client``), as in test_api_import_answers.py.

Albums are looked up in the fake metadata source (tests/conftest.py). For
Pastel Blues it offers a close match first, whose second title spells an
apostrophe differently from the file's.
"""

import errno
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path, PurePosixPath

import pytest
lazy from fastapi.testclient import TestClient

from beets_ui.models.duplicates import AlbumName, DuplicateOutcome
from beets_ui.models.import_results import ImportedAlbum, RemovedAlbum
from beets_ui.models.imports import ImportFailed, ImportReviewing
from beets_ui.models.left_out import LeftOutFile
from beets_ui.models.review import AlbumReview, ReviewedTrack, TagComparison
from tests import fake_source
from tests.importing import (
    LIBRARY_AS_READ,
    PASTEL_BLUES_COPIES,
    Areas,
    album_count,
    albums_folder,
    answer,
    answer_settled,
    cleanup_backups,
    current,
    files,
    import_as_is,
    settle,
    start_waiting,
    tracks,
)
from tests.seed import AGAETIS_BYRJUN, PASTEL_BLUES

CLOSE_MATCH = 0

PASTEL_BLUES_COVER = [LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")]

PASTEL_BLUES_AS_READ = [
    ("Be My Husband", "Nina Simone", "Pastel Blues"),
    ("Nobody Knows You When You're Down and Out", "Nina Simone", "Pastel Blues"),
]
"""Pastel Blues' tracks with its files' own tags, as ``tracks`` reads them."""

IMPORTED_ONCE = AlbumName(album_id=1, album_artist="Nina Simone", album="Pastel Blues")


def _reviewing(client: TestClient, body: dict[str, str | int]) -> ImportReviewing:
    """Answer, and return the import once the album waits in its review."""
    status = answer_settled(client, body)
    assert isinstance(status, ImportReviewing), status
    return status


def _add_as_is(client: TestClient, folder: str = PASTEL_BLUES) -> ImportReviewing:
    """Import ``folder``, and add its first album with its files' own tags."""
    waiting = start_waiting(client, folder)
    return _reviewing(client, {"action": "as_is", "album": waiting.question.album, "revision": 1})


def _tag(tags: list[TagComparison], name: str) -> TagComparison | None:
    return next((tag for tag in tags if tag.tag == name), None)


def test_an_album_waits_in_its_review_with_every_tag_before_and_now_read_from_its_files(
    areas: Areas,
) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        status = _reviewing(
            client,
            {
                "action": "apply",
                "album": waiting.question.album,
                "revision": 1,
                "candidate": CLOSE_MATCH,
            },
        )
        # It is in the library already.
        in_library = tracks(client)

    review = status.review
    assert review.model_copy(update={"tags": [], "tracks": []}) == AlbumReview(
        album=waiting.question.album,
        album_id=1,
        album_artist="Nina Simone",
        album_title="Pastel Blues",
        release_id="fake-pastel-blues",
        track_count=2,
        folders=[PASTEL_BLUES],
        path="Nina Simone/Pastel Blues",
        duplicates=None,
        tags=[],
        tracks=[],
    )
    assert in_library == [
        *LIBRARY_AS_READ,
        ("Be My Husband", "Nina Simone", "Pastel Blues"),
        ("Nobody Knows You When You\u2019re Down and Out", "Nina Simone", "Pastel Blues"),
    ]
    # The album's tags: those both tracks agree on, before and now.
    assert _tag(review.tags, "album") == TagComparison(
        tag="album", before="Pastel Blues", now="Pastel Blues", change="unchanged"
    )
    assert _tag(review.tags, "label") == TagComparison(
        tag="label", before=None, now="Philips", change="added"
    )
    assert _tag(review.tags, "mb_albumid") == TagComparison(
        tag="mb_albumid", before=None, now="fake-pastel-blues", change="added"
    )
    # Titles differ between tracks, so each track lists its own.
    assert _tag(review.tags, "title") is None
    assert [track.model_copy(update={"tags": []}) for track in review.tracks] == [
        ReviewedTrack(
            original=f"{PASTEL_BLUES}/01 Be My Husband.flac",
            path="Nina Simone/Pastel Blues/01 Be My Husband.flac",
            original_error=None,
            tags=[],
        ),
        ReviewedTrack(
            original=f"{PASTEL_BLUES}/02 Nobody Knows You When You're Down and Out.mp3",
            path="Nina Simone/Pastel Blues/02 Nobody Knows You When You\u2019re Down and Out.mp3",
            original_error=None,
            tags=[],
        ),
    ]
    first, second = review.tracks
    assert _tag(first.tags, "title") == TagComparison(
        tag="title", before="Be My Husband", now="Be My Husband", change="unchanged"
    )
    assert _tag(second.tags, "title") == TagComparison(
        tag="title",
        before="Nobody Knows You When You're Down and Out",
        now="Nobody Knows You When You\u2019re Down and Out",
        change="changed",
    )
    # Every tag listed has a value in one file at least, and is marked as it changed.
    for tag in [*review.tags, *first.tags, *second.tags]:
        assert (tag.before, tag.now) != (None, None)
        expected = {
            (False, False): "unchanged" if tag.before == tag.now else "changed",
            (True, False): "added",
            (False, True): "removed",
        }[(tag.before is None, tag.now is None)]
        assert tag.change == expected, tag


def test_keeping_the_album_leaves_it_in_the_library_and_ends_the_import(areas: Areas) -> None:
    inbox = files(areas.inbox)
    with areas.client() as client:
        reviewing = _add_as_is(client)

        status = answer_settled(client, {"action": "keep", "album": reviewing.review.album})

        assert status.status == "finished"
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=[PASTEL_BLUES],
                tags="own",
                album_id=1,
                track_count=2,
                left_out=PASTEL_BLUES_COVER,
                duplicates=None,
            )
        ]
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
    assert sorted(path for path, kind in files(areas.music).items() if kind != "folder") == sorted(
        PASTEL_BLUES_COPIES
    )
    assert files(areas.inbox) == inbox


def test_removing_the_album_deletes_its_rows_copies_art_and_emptied_folders(
    areas: Areas,
) -> None:
    inbox = files(areas.inbox)
    with areas.client() as client:
        reviewing = _add_as_is(client)
        # No plugin fetches art yet, so the album is given some by hand.
        cover = areas.music / "Nina Simone" / "Pastel Blues" / "cover.jpg"
        cover.write_bytes(b"\xff\xd8")
        with closing(sqlite3.connect(areas.library)) as conn, conn:
            _ = conn.execute("UPDATE albums SET artpath = ?", (os.fsencode(cover),))

        status = answer_settled(client, {"action": "remove", "album": reviewing.review.album})

        assert status.status == "finished"
        assert status.albums == [
            RemovedAlbum(
                result="removed", folders=[PASTEL_BLUES], left_out=PASTEL_BLUES_COVER, replaced=[]
            )
        ]
        assert tracks(client) == LIBRARY_AS_READ
    assert album_count(areas.library) == 0
    assert files(areas.music) == {}
    assert files(areas.inbox) == inbox


def test_removing_an_album_that_replaced_another_names_the_replaced_album_as_gone(
    areas: Areas,
) -> None:
    with areas.client() as client:
        _ = import_as_is(client, PASTEL_BLUES)
        waiting = start_waiting(client, PASTEL_BLUES)
        reviewing = _reviewing(
            client,
            {
                "action": "as_is",
                "album": waiting.question.album,
                "revision": 1,
                "duplicate_action": "replace",
            },
        )

        status = answer_settled(client, {"action": "remove", "album": reviewing.review.album})

        assert reviewing.review.duplicates == DuplicateOutcome(
            action="replace", albums=[IMPORTED_ONCE]
        )
        assert status.status == "finished"
        assert status.albums == [
            RemovedAlbum(
                result="removed",
                folders=[PASTEL_BLUES],
                left_out=PASTEL_BLUES_COVER,
                replaced=[IMPORTED_ONCE],
            )
        ]
        assert tracks(client) == LIBRARY_AS_READ
    assert album_count(areas.library) == 0
    assert files(areas.music) == {}


def test_the_next_album_is_not_looked_up_or_asked_about_until_the_review_is_answered(
    areas: Areas,
) -> None:
    """Open question 2 in docs/design/import.md."""
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        fake_source.searched.clear()
        reviewing = _add_as_is(client, two)
        time.sleep(0.2)
        still = current(client)
        looked_up = list(fake_source.searched)

        status = answer_settled(client, {"action": "keep", "album": reviewing.review.album})

        assert fake_source.searched == ["Nina Simone", "Sigur Rós"]
    assert looked_up == ["Nina Simone"]
    assert isinstance(still, ImportReviewing)
    assert status.status == "waiting"
    assert status.question.folders == [f"{two}/{AGAETIS_BYRJUN}"]
    assert [album.result for album in status.albums] == ["imported"]


def test_stopping_during_the_review_keeps_the_album_and_ends_the_import(areas: Areas) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        reviewing = _add_as_is(client, two)

        status = answer_settled(client, {"action": "stop", "album": reviewing.review.album})

        assert status.status == "stopped"
        assert [album.result for album in status.albums] == ["imported", "not_imported"]
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]


def test_the_app_shuts_down_within_seconds_during_a_review_and_keeps_the_album(
    areas: Areas,
) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    client = areas.client()
    with client:
        _ = _add_as_is(client, two)
        stopping = time.monotonic()
    shutdown = time.monotonic() - stopping

    status = current(client)

    assert shutdown < 3
    assert status is not None
    assert status.status == "stopped"
    assert [album.result for album in status.albums] == ["imported", "not_imported"]
    assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]


def test_a_restart_during_a_review_finds_nothing_to_clean_up(areas: Areas) -> None:
    """The album is fully saved by then, and its record deleted."""
    with areas.client() as client:
        _ = _add_as_is(client)
        music = files(areas.music)

        with areas.client() as restarted:
            after_restart = current(restarted)
            restarted_tracks = tracks(restarted)

    assert after_restart is None
    assert cleanup_backups(areas) == []
    assert restarted_tracks == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
    assert files(areas.music) == music


def test_a_removal_that_cannot_delete_a_file_fails_the_import_and_names_it(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    unlink = Path.unlink
    stuck = PurePosixPath(PASTEL_BLUES_COPIES[1]).name

    def failing_unlink(path: Path, *, missing_ok: bool = False) -> None:
        if path.name == stuck:
            raise PermissionError(errno.EACCES, "Permission denied")
        unlink(path, missing_ok=missing_ok)

    with areas.client() as client:
        reviewing = _add_as_is(client)
        monkeypatch.setattr(Path, "unlink", failing_unlink)

        status = answer_settled(client, {"action": "remove", "album": reviewing.review.album})

        monkeypatch.undo()
        assert isinstance(status, ImportFailed)
        assert status.message == (
            "The album was removed from the library, but deleting its files failed "
            f"(PermissionError: Permission denied). Files left in the music folder: "
            f"{PASTEL_BLUES_COPIES[1]}."
        )
        assert status.interrupted is None
        # No album is left whose files are gone.
        assert tracks(client) == LIBRARY_AS_READ
    assert album_count(areas.library) == 0
    assert [path for path, kind in files(areas.music).items() if kind != "folder"] == [
        PASTEL_BLUES_COPIES[1]
    ]


@pytest.mark.usefixtures("short_lock_waits")
def test_a_removal_that_cannot_change_the_library_fails_the_import_and_deletes_nothing(
    areas: Areas,
) -> None:
    with areas.client() as client:
        reviewing = _add_as_is(client)
        music = files(areas.music)
        with closing(sqlite3.connect(areas.library, isolation_level=None)) as writer:
            _ = writer.execute("BEGIN IMMEDIATE")

            status = answer_settled(client, {"action": "remove", "album": reviewing.review.album})

            _ = writer.execute("ROLLBACK")
        assert isinstance(status, ImportFailed)
        assert status.message.startswith("The album could not be removed from the library: ")
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
    assert album_count(areas.library) == 1
    assert files(areas.music) == music


def test_answering_a_review_returns_the_import_as_it_goes_on(areas: Areas) -> None:
    with areas.client() as client:
        reviewing = _add_as_is(client)

        response = answer(client, {"action": "keep", "album": reviewing.review.album})
        _ = settle(client)

    assert response.status_code == 202
    assert response.json()["status"] == "running"
