"""The review of each album an import saves: every tag before and now, kept
or removed by the answer, and stopping or restarting while it waits. Refusals
of review answers are in test_api_import_answer_refusals.py. Each test runs
the app's lifespan (``with client``), as in test_api_import_answers.py.

Albums are looked up in the fake metadata source (tests/conftest.py). For
Pastel Blues it offers a close match first, whose second title spells an
apostrophe differently from the file's.
"""

import os
import sqlite3
import time
from contextlib import closing

lazy import pytest

from beets_ui.models.duplicates import AlbumName, DuplicateOutcome
from beets_ui.models.import_results import FailedAlbum, ImportedAlbum, RemovedAlbum
from beets_ui.models.imports import ImportFailed, ImportReviewing
from beets_ui.models.left_out import LeftOutFile
from beets_ui.models.review import AlbumReview, ReviewedTrack, TagComparison
from tests import fake_source
from tests.importing import (
    LIBRARY_AS_READ,
    PASTEL_BLUES_AS_READ,
    PASTEL_BLUES_COPIES,
    TRIO,
    TRIO_THIRD,
    Areas,
    add_as_is_for_review,
    album_count,
    albums_folder,
    answer,
    answer_settled,
    build_trio,
    cleanup_backups,
    current,
    files,
    import_as_is,
    reviewing,
    settle,
    start_waiting,
    tracks,
)
from tests.seed import AGAETIS_BYRJUN, PASTEL_BLUES

CLOSE_MATCH = 0

PASTEL_BLUES_COVER = [LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")]

IMPORTED_ONCE = AlbumName(album_id=1, album_artist="Nina Simone", album="Pastel Blues")


def _tag(tags: list[TagComparison], name: str) -> TagComparison | None:
    return next((tag for tag in tags if tag.tag == name), None)


def test_an_album_waits_in_its_review_with_every_tag_before_and_now_read_from_its_files(
    areas: Areas,
) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        status = reviewing(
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
    assert review.model_copy(update={"tags": [], "tracks": [], "editable": []}) == AlbumReview(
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
        editable=[],
        save_error=None,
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
            copy_error=None,
            tags=[],
        ),
        ReviewedTrack(
            original=f"{PASTEL_BLUES}/02 Nobody Knows You When You're Down and Out.mp3",
            path="Nina Simone/Pastel Blues/02 Nobody Knows You When You\u2019re Down and Out.mp3",
            original_error=None,
            copy_error=None,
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
        waiting_review = add_as_is_for_review(client, PASTEL_BLUES)

        status = answer_settled(client, {"action": "keep", "album": waiting_review.review.album})

        assert status.status == "finished"
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=[PASTEL_BLUES],
                tags="own",
                edited=False,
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
        waiting_review = add_as_is_for_review(client, PASTEL_BLUES)
        # No plugin fetches art yet, so the album is given some by hand.
        cover = areas.music / "Nina Simone" / "Pastel Blues" / "cover.jpg"
        cover.write_bytes(b"\xff\xd8")
        with closing(sqlite3.connect(areas.library)) as conn, conn:
            _ = conn.execute("UPDATE albums SET artpath = ?", (os.fsencode(cover),))

        status = answer_settled(client, {"action": "remove", "album": waiting_review.review.album})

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
        waiting_review = reviewing(
            client,
            {
                "action": "as_is",
                "album": waiting.question.album,
                "revision": 1,
                "duplicate_action": "replace",
            },
        )

        status = answer_settled(client, {"action": "remove", "album": waiting_review.review.album})

        assert waiting_review.review.duplicates == DuplicateOutcome(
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
        waiting_review = add_as_is_for_review(client, two)
        time.sleep(0.2)
        still = current(client)
        looked_up = list(fake_source.searched)

        status = answer_settled(client, {"action": "keep", "album": waiting_review.review.album})

        assert fake_source.searched == ["Nina Simone", "Sigur Rós"]
    assert looked_up == ["Nina Simone"]
    assert isinstance(still, ImportReviewing)
    assert status.status == "waiting"
    assert status.question.folders == [f"{two}/{AGAETIS_BYRJUN}"]
    assert [album.result for album in status.albums] == ["imported"]


def test_stopping_during_the_review_keeps_the_album_and_ends_the_import(areas: Areas) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        waiting_review = add_as_is_for_review(client, two)

        status = answer_settled(client, {"action": "stop", "album": waiting_review.review.album})

        assert status.status == "stopped"
        assert [album.result for album in status.albums] == ["imported", "not_imported"]
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]


def test_the_app_shuts_down_within_seconds_during_a_review_and_keeps_the_album(
    areas: Areas,
) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    client = areas.client()
    with client:
        _ = add_as_is_for_review(client, two)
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
        _ = add_as_is_for_review(client, PASTEL_BLUES)
        music = files(areas.music)

        with areas.client() as restarted:
            after_restart = current(restarted)
            restarted_tracks = tracks(restarted)

    assert after_restart is None
    assert cleanup_backups(areas) == []
    assert restarted_tracks == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
    assert files(areas.music) == music


def test_a_removal_meant_for_an_album_reviewed_before_a_restart_is_refused(
    areas: Areas,
) -> None:
    """A page left open across a restart, still showing the album it kept,
    cannot remove the album reviewed after it.
    """
    with areas.client() as client:
        before_restart = add_as_is_for_review(client, PASTEL_BLUES).review.album

    with areas.client() as client:
        after_restart = add_as_is_for_review(client, AGAETIS_BYRJUN).review.album
        music = files(areas.music)

        response = answer(client, {"action": "remove", "album": before_restart})

        assert response.status_code == 409, response.text
        assert response.json() == {
            "error": "album_not_current",
            "message": (
                f"Album {before_restart} is not waiting for an answer; album {after_restart} is."
            ),
        }
        still = current(client)
        assert isinstance(still, ImportReviewing)
        assert still.review.album == after_restart
        assert tracks(client) == [
            *LIBRARY_AS_READ,
            *PASTEL_BLUES_AS_READ,
            ("Svefn-g-englar", "Sigur Rós", "Ágætis byrjun"),
            ("Starálfur", "Sigur Rós", "Ágætis byrjun"),
        ]
    assert files(areas.music) == music


def test_answering_a_review_returns_the_import_as_it_goes_on(areas: Areas) -> None:
    with areas.client() as client:
        waiting_review = add_as_is_for_review(client, PASTEL_BLUES)

        response = answer(client, {"action": "keep", "album": waiting_review.review.album})
        _ = settle(client)

    assert response.status_code == 202
    assert response.json()["status"] == "running"


def test_removed_and_failed_albums_list_the_files_their_release_had_no_track_for(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_trio(areas.inbox)
    apply = {"action": "apply", "revision": 1, "candidate": 0}
    with areas.client() as client:
        first = reviewing(client, {**apply, "album": start_waiting(client, TRIO).question.album})

        removed = answer_settled(client, {"action": "remove", "album": first.review.album})

        assert removed.status == "finished"
        assert removed.albums == [
            RemovedAlbum(result="removed", folders=[TRIO], left_out=[TRIO_THIRD], replaced=[])
        ]

        def failing_review(*_args: object) -> None:
            raise RuntimeError

        monkeypatch.setattr("beets_ui.library.settling.album_review", failing_review)
        again = start_waiting(client, TRIO)

        failed = answer_settled(client, {**apply, "album": again.question.album})

        assert isinstance(failed, ImportFailed)
        assert [album.left_out for album in failed.albums] == [[TRIO_THIRD]]
        assert isinstance(failed.albums[0], FailedAlbum)
