"""Looking albums up, POST /api/import/answer, and shutting down while an
import waits. Refused answers are in test_api_import_answer_refusals.py.

Albums are looked up in the fake metadata source (tests/conftest.py), which
offers the releases in tests.seed.RELEASES. Each test runs the app's
lifespan (``with client``), so that an import still waiting when the test
ends is stopped.
"""

import time

lazy from fastapi.testclient import TestClient

from beets_ui.models.imports import (
    AlbumQuestion,
    Candidate,
    ImportedAlbum,
    ImportFailed,
    ImportStatus,
    ImportWaiting,
    LeftOutFile,
    NotImportedAlbum,
    SkippedAlbum,
    SkippedByAnswer,
)
from tests.importing import (
    LIBRARY_AS_READ,
    Areas,
    albums_folder,
    answer,
    answer_settled,
    current,
    files,
    import_as_is,
    music_files,
    settle,
    start_waiting,
    tracks,
)
from tests.inbox_builder import InboxFile, build_inbox, read_tags
from tests.seed import (
    AGAETIS_BYRJUN,
    FULL_DISK_RELEASE,
    PASTEL_BLUES,
    SHORT_RELEASE,
    UNREACHABLE_ARTIST,
    WHITE_ALBUM,
)

PASTEL_BLUES_CANDIDATES = [
    Candidate(
        artist="Nina Simone",
        album="Pastel Blues",
        year=1965,
        track_count=2,
        match=100.0,
        data_source="FakeSource",
    ),
    # The release has a track with no file.
    Candidate(
        artist="Nina Simone",
        album="Pastel Blues",
        year=2006,
        track_count=3,
        match=84.0,
        data_source="FakeSource",
    ),
    Candidate(
        artist="Nina Simone",
        album="Little Girl Blue",
        year=1959,
        track_count=2,
        match=49.3,
        data_source="FakeSource",
    ),
]


CLOSE_MATCH = 0


PASTEL_BLUES_COVER = [LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")]


def _ended(client: TestClient) -> ImportStatus:
    status = settle(client)
    assert status.status in ("finished", "stopped", "failed"), status
    return status


def test_an_import_waits_on_each_album_with_its_candidates_best_first(areas: Areas) -> None:
    """The spike's question (open question 1 in docs/design/import.md): the
    import waits in Beets' choose_match until an answer arrives, then the
    next album waits in turn.
    """
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        first = start_waiting(client, two)

        second = answer_settled(client, {"action": "apply", "album": 1, "candidate": CLOSE_MATCH})

        assert first == ImportWaiting(
            status="waiting",
            folder=two,
            albums=[],
            left_out=[],
            question=AlbumQuestion(
                album=1,
                folders=[f"{two}/{PASTEL_BLUES}"],
                left_out=[LeftOutFile(path=f"{two}/{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
                candidates=PASTEL_BLUES_CANDIDATES,
                lookup_error=None,
            ),
        )
        assert isinstance(second, ImportWaiting)
        assert second.question == AlbumQuestion(
            album=2,
            folders=[f"{two}/{AGAETIS_BYRJUN}"],
            left_out=[],
            candidates=[
                Candidate(
                    artist="Sigur Rós",
                    album="Ágætis byrjun",
                    year=1999,
                    track_count=2,
                    match=100.0,
                    data_source="FakeSource",
                )
            ],
            lookup_error=None,
        )
        # The pipeline runs on one thread: the first album has saved before
        # the second waits.
        assert second.albums == [
            ImportedAlbum(
                result="imported",
                folders=[f"{two}/{PASTEL_BLUES}"],
                tags="candidate",
                album_id=1,
                track_count=2,
                left_out=[LeftOutFile(path=f"{two}/{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
            )
        ]


def test_applying_a_candidate_stores_its_tags_in_the_library_and_the_files(
    areas: Areas,
) -> None:
    inbox_before = files(areas.inbox)
    with areas.client() as client:
        _ = start_waiting(client, PASTEL_BLUES)

        status = answer_settled(client, {"action": "apply", "album": 1, "candidate": CLOSE_MATCH})

        assert status.status == "finished"
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=[PASTEL_BLUES],
                tags="candidate",
                album_id=1,
                track_count=2,
                left_out=PASTEL_BLUES_COVER,
            )
        ]
        # The release's spelling, not the file's.
        assert tracks(client) == [
            *LIBRARY_AS_READ,
            ("Be My Husband", "Nina Simone", "Pastel Blues"),
            ("Nobody Knows You When You\u2019re Down and Out", "Nina Simone", "Pastel Blues"),
        ]
    copied = [read_tags(path) for path in music_files(areas)]
    assert [(tags.title, tags.label, tags.mb_albumid) for tags in copied] == [
        ("Be My Husband", "Philips", "fake-pastel-blues"),
        ("Nobody Knows You When You\u2019re Down and Out", "Philips", "fake-pastel-blues"),
    ]
    assert files(areas.inbox) == inbox_before


def test_a_candidate_tag_write_that_fails_fails_the_import_and_cleans_up_the_album(
    areas: Areas,
) -> None:
    """As when the disk is full: Beets' own import would log it and keep the
    album, with files whose tags disagree with the library's.
    """
    build_inbox(
        areas.inbox / "Full",
        [InboxFile("01 Song.mp3", "mp3", title="Song", artist="The Full Disk", album="No Room")],
    )
    inbox_before = files(areas.inbox)
    with areas.client() as client:
        waiting = start_waiting(client, "Full")
        assert waiting.question.candidates[0].album == FULL_DISK_RELEASE.album

        status = answer_settled(client, {"action": "apply", "album": 1, "candidate": 0})

        assert isinstance(status, ImportFailed)
        assert status.message == "WriteError"
        assert status.albums == []
        assert status.interrupted is not None
        assert status.interrupted.folders == ["Full"]
        assert status.interrupted.cleanup == "done"
        assert tracks(client) == LIBRARY_AS_READ
    assert files(areas.music) == {}
    assert files(areas.inbox) == inbox_before


def test_answering_as_is_imports_the_files_own_tags(areas: Areas) -> None:
    inbox_before = files(areas.inbox)
    with areas.client() as client:
        _ = start_waiting(client, PASTEL_BLUES)

        status = answer_settled(client, {"action": "as_is", "album": 1})

        assert status.status == "finished"
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=[PASTEL_BLUES],
                tags="own",
                album_id=1,
                track_count=2,
                left_out=PASTEL_BLUES_COVER,
            )
        ]
        assert tracks(client) == [
            *LIBRARY_AS_READ,
            ("Be My Husband", "Nina Simone", "Pastel Blues"),
            ("Nobody Knows You When You're Down and Out", "Nina Simone", "Pastel Blues"),
        ]
    # Copied unchanged.
    audio = [
        f"{PASTEL_BLUES}/01 Be My Husband.flac",
        f"{PASTEL_BLUES}/02 Nobody Knows You When You're Down and Out.mp3",
    ]
    copied = [digest for digest in files(areas.music).values() if digest != "folder"]
    assert sorted(copied) == sorted(inbox_before[path] for path in audio)


def test_skipping_an_album_leaves_it_out_and_goes_on_with_the_next(areas: Areas) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        _ = start_waiting(client, two)

        second = answer_settled(client, {"action": "skip", "album": 1})
        status = answer_settled(client, {"action": "as_is", "album": 2})

        assert isinstance(second, ImportWaiting)
        assert second.question.album == 2
        assert second.albums == [
            SkippedByAnswer(
                result="skipped",
                folders=[f"{two}/{PASTEL_BLUES}"],
                left_out=[LeftOutFile(path=f"{two}/{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
            )
        ]
        assert status.status == "finished"
        assert [album.result for album in status.albums] == ["skipped", "imported"]
        assert tracks(client) == [
            *LIBRARY_AS_READ,
            ("Svefn-g-englar", "Sigur Rós", "Ágætis byrjun"),
            ("Starálfur", "Sigur Rós", "Ágætis byrjun"),
        ]


def test_stopping_keeps_albums_already_imported_and_imports_no_more(areas: Areas) -> None:
    three = albums_folder(areas, "Three", [PASTEL_BLUES, AGAETIS_BYRJUN, WHITE_ALBUM])
    with areas.client() as client:
        _ = start_waiting(client, three)
        second = answer_settled(client, {"action": "apply", "album": 1, "candidate": CLOSE_MATCH})

        stopped = answer(client, {"action": "stop", "album": 2})
        status = _ended(client)

        assert isinstance(second, ImportWaiting)
        assert second.question.album == 2
        assert stopped.status_code == 202, stopped.text
        assert status.status == "stopped"
        assert [(album.result, album.folders) for album in status.albums] == [
            ("imported", [f"{three}/{PASTEL_BLUES}"]),
            ("not_imported", [f"{three}/{AGAETIS_BYRJUN}"]),
            (
                "not_imported",
                [
                    f"{three}/{WHITE_ALBUM}",
                    f"{three}/{WHITE_ALBUM}/CD1",
                    f"{three}/{WHITE_ALBUM}/CD2",
                ],
            ),
        ]
        assert status.albums[1] == NotImportedAlbum(
            result="not_imported", folders=[f"{three}/{AGAETIS_BYRJUN}"], left_out=[]
        )
        assert [album for _, _, album in tracks(client)] == [
            "Single",
            "Pastel Blues",
            "Pastel Blues",
        ]
    assert len(music_files(areas)) == 2


def test_files_a_release_has_no_track_for_are_reported_as_left_out(areas: Areas) -> None:
    build_inbox(
        areas.inbox / "Trio",
        [
            InboxFile(
                f"0{number} {title}.mp3",
                "mp3",
                title=title,
                artist=SHORT_RELEASE.artist,
                album=SHORT_RELEASE.album,
                track=number,
            )
            for number, title in enumerate(("One", "Two", "Three"), start=1)
        ],
    )
    with areas.client() as client:
        waiting = start_waiting(client, "Trio")

        status = answer_settled(client, {"action": "apply", "album": 1, "candidate": 0})

        assert [c.track_count for c in waiting.question.candidates] == [2]
        assert status.status == "finished"
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=["Trio"],
                tags="candidate",
                album_id=1,
                track_count=2,
                left_out=[LeftOutFile(path="Trio/03 Three.mp3", reason="no_track_in_release")],
            )
        ]
        assert [title for title, _, _ in tracks(client)] == ["Hey Jude", "One", "Two"]


def test_an_album_with_no_candidates_waits_for_its_own_tags_or_a_skip(areas: Areas) -> None:
    with areas.client() as client:
        first = start_waiting(client, WHITE_ALBUM)

        assert first.question.candidates == []
        assert first.question.lookup_error is None


def test_a_failed_lookup_is_reported_on_the_question_and_the_import_goes_on(
    areas: Areas,
) -> None:
    build_inbox(
        areas.inbox / "Offline",
        [InboxFile("01 Song.mp3", "mp3", title="Song", artist=UNREACHABLE_ARTIST, album="Away")],
    )
    with areas.client() as client:
        waiting = start_waiting(client, "Offline")

        status = answer_settled(client, {"action": "as_is", "album": 1})

        assert waiting.question.candidates == []
        assert waiting.question.lookup_error == "ConnectionError"
        assert status.status == "finished"
        assert ("Song", UNREACHABLE_ARTIST, "Away") in tracks(client)


def test_an_album_matching_one_in_the_library_is_still_skipped_as_a_duplicate(
    areas: Areas,
) -> None:
    with areas.client() as client:
        _ = import_as_is(client, PASTEL_BLUES)
        before = tracks(client)
        waiting = start_waiting(client, PASTEL_BLUES)

        status = answer_settled(
            client,
            {"action": "apply", "album": waiting.question.album, "candidate": CLOSE_MATCH},
        )

        assert status.status == "finished"
        assert status.albums == [
            SkippedAlbum(
                result="skipped_duplicate", folders=[PASTEL_BLUES], left_out=PASTEL_BLUES_COVER
            )
        ]
        assert tracks(client) == before


# Shutting down.


def test_the_app_shuts_down_within_seconds_while_an_import_waits(areas: Areas) -> None:
    """The waiting album is not imported, and the import ends: an import
    waiting for an answer would otherwise wait forever.
    """
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    client = areas.client()
    with client:
        _ = start_waiting(client, two)
        stopping = time.monotonic()
    shutdown = time.monotonic() - stopping

    status = current(client)

    assert shutdown < 3
    assert status is not None
    assert status.status == "stopped"
    assert [album.result for album in status.albums] == ["not_imported", "not_imported"]
    assert tracks(client) == LIBRARY_AS_READ
    assert files(areas.music) == {}


def test_shutting_down_keeps_an_album_already_answered(areas: Areas) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    client = areas.client()
    with client:
        _ = start_waiting(client, two)
        _ = answer(client, {"action": "as_is", "album": 1})

    status = current(client)

    assert status is not None
    assert status.status == "stopped"
    assert [album.result for album in status.albums] == ["imported", "not_imported"]
    assert len(music_files(areas)) == 2


def test_shutting_down_after_an_import_has_finished_leaves_it_finished(areas: Areas) -> None:
    client = areas.client()
    with client:
        _ = import_as_is(client, PASTEL_BLUES)

    status = current(client)

    assert status is not None
    assert status.status == "finished"
