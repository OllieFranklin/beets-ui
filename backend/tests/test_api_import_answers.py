"""Looking albums up, and POST /api/import/answer.

Albums are looked up in the fake metadata source (tests/conftest.py), which
offers the releases in tests.seed.RELEASES. Each test runs the app's
lifespan (``with client``), so that an import still waiting when the test
ends is stopped.
"""

import time
lazy from collections.abc import Sequence
lazy from pathlib import Path

import pytest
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
    Areas,
    answer,
    answer_settled,
    current,
    files,
    import_as_is,
    make_areas,
    settle,
    tracks,
)
from tests.inbox_builder import InboxFile, build_inbox, read_tags
from tests.seed import (
    AGAETIS_BYRJUN,
    FULL_DISK_RELEASE,
    INBOX_FILES,
    PASTEL_BLUES,
    SHORT_RELEASE,
    UNREACHABLE_ARTIST,
    WHITE_ALBUM,
)

LIBRARY = [("Hey Jude", "The Beatles", "Single")]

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


@pytest.fixture
def areas(tmp_path: Path) -> Areas:
    return make_areas(tmp_path)


def _albums_folder(areas: Areas, name: str, albums: Sequence[str]) -> str:
    """A folder in the inbox holding copies of the demo inbox's ``albums``, in
    that order (Beets' order is by name). Returns its name.
    """
    build_inbox(
        areas.inbox / name,
        [file for file in INBOX_FILES if file.path.split("/")[0] in albums],
    )
    return name


def _start(client: TestClient, folder: str) -> ImportWaiting:
    """Start importing ``folder``, and return its status once the first album waits."""
    response = client.post("/api/import", json={"folder": folder})
    assert response.status_code == 202, response.text
    return _waiting(client)


def _waiting(client: TestClient) -> ImportWaiting:
    status = settle(client)
    assert isinstance(status, ImportWaiting), status
    return status


def _ended(client: TestClient) -> ImportStatus:
    status = settle(client)
    assert status.status in ("finished", "stopped", "failed"), status
    return status


def _music_files(areas: Areas) -> list[Path]:
    return sorted(path for path in areas.music.rglob("*") if path.is_file())


def test_an_import_waits_on_each_album_with_its_candidates_best_first(areas: Areas) -> None:
    """The spike's question (open question 1 in docs/design/import.md): the
    import waits in Beets' choose_match until an answer arrives, then the
    next album waits in turn.
    """
    two = _albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        first = _start(client, two)

        second = answer_settled(client, {"action": "apply", "album": 1, "candidate": CLOSE_MATCH})

        assert first == ImportWaiting(
            status="waiting",
            folder=two,
            albums=[],
            left_out=[],
            question=AlbumQuestion(
                album=1,
                folders=[f"{two}/{PASTEL_BLUES}"],
                candidates=PASTEL_BLUES_CANDIDATES,
                lookup_error=None,
            ),
        )
        assert isinstance(second, ImportWaiting)
        assert second.question == AlbumQuestion(
            album=2,
            folders=[f"{two}/{AGAETIS_BYRJUN}"],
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
        _ = _start(client, PASTEL_BLUES)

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
            *LIBRARY,
            ("Be My Husband", "Nina Simone", "Pastel Blues"),
            ("Nobody Knows You When You\u2019re Down and Out", "Nina Simone", "Pastel Blues"),
        ]
    copied = [read_tags(path) for path in _music_files(areas)]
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
        waiting = _start(client, "Full")
        assert waiting.question.candidates[0].album == FULL_DISK_RELEASE.album

        status = answer_settled(client, {"action": "apply", "album": 1, "candidate": 0})

        assert isinstance(status, ImportFailed)
        assert status.message == "WriteError"
        assert status.albums == []
        assert status.interrupted is not None
        assert status.interrupted.folders == ["Full"]
        assert status.interrupted.cleanup == "done"
        assert tracks(client) == LIBRARY
    assert files(areas.music) == {}
    assert files(areas.inbox) == inbox_before


def test_answering_as_is_imports_the_files_own_tags(areas: Areas) -> None:
    inbox_before = files(areas.inbox)
    with areas.client() as client:
        _ = _start(client, PASTEL_BLUES)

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
            *LIBRARY,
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
    two = _albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        _ = _start(client, two)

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
            *LIBRARY,
            ("Svefn-g-englar", "Sigur Rós", "Ágætis byrjun"),
            ("Starálfur", "Sigur Rós", "Ágætis byrjun"),
        ]


def test_stopping_keeps_albums_already_imported_and_imports_no_more(areas: Areas) -> None:
    three = _albums_folder(areas, "Three", [PASTEL_BLUES, AGAETIS_BYRJUN, WHITE_ALBUM])
    with areas.client() as client:
        _ = _start(client, three)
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
    assert len(_music_files(areas)) == 2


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
        waiting = _start(client, "Trio")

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
        first = _start(client, WHITE_ALBUM)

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
        waiting = _start(client, "Offline")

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
        waiting = _start(client, PASTEL_BLUES)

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


# Refused answers: each leaves the import as it was.


def _assert_refused(
    client: TestClient, body: dict[str, str | int], status_code: int, error: dict[str, str]
) -> None:
    before = current(client)

    response = answer(client, body)

    assert response.status_code == status_code, response.text
    assert response.json() == error
    assert current(client) == before


def test_an_answer_when_no_import_has_started_is_refused(areas: Areas) -> None:
    with areas.client() as client:
        _assert_refused(
            client,
            {"action": "as_is", "album": 1},
            409,
            {"error": "not_waiting", "message": "No import is waiting for an answer."},
        )
        assert current(client) is None


def test_an_answer_after_the_import_has_finished_is_refused(areas: Areas) -> None:
    with areas.client() as client:
        _ = import_as_is(client, PASTEL_BLUES)

        _assert_refused(
            client,
            {"action": "as_is", "album": 1},
            409,
            {"error": "not_waiting", "message": "No import is waiting for an answer."},
        )
    assert tracks(areas.client()) == [
        *LIBRARY,
        ("Be My Husband", "Nina Simone", "Pastel Blues"),
        ("Nobody Knows You When You're Down and Out", "Nina Simone", "Pastel Blues"),
    ]


@pytest.mark.parametrize("action", ["apply", "as_is", "skip", "stop"])
def test_an_answer_for_an_album_that_is_not_waiting_is_refused(areas: Areas, action: str) -> None:
    two = _albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        _ = _start(client, two)
        second = answer_settled(client, {"action": "as_is", "album": 1})
        body: dict[str, str | int] = {"action": action, "album": 1}
        if action == "apply":
            body["candidate"] = 0

        _assert_refused(
            client,
            body,
            409,
            {
                "error": "album_not_current",
                "message": "Album 1 is not waiting for an answer; album 2 is.",
            },
        )
        assert isinstance(second, ImportWaiting)


def test_an_answer_meant_for_an_earlier_import_is_refused(areas: Areas) -> None:
    """Album numbers count across imports: a page still showing the first
    import's album cannot answer the next import's first album.
    """
    with areas.client() as client:
        first = _start(client, PASTEL_BLUES)
        _ = answer_settled(client, {"action": "stop", "album": first.question.album})
        second = _start(client, AGAETIS_BYRJUN)

        _assert_refused(
            client,
            {"action": "apply", "album": first.question.album, "candidate": 0},
            409,
            {
                "error": "album_not_current",
                "message": "Album 1 is not waiting for an answer; album 2 is.",
            },
        )
        assert second.question.album == 2
        assert second.question.folders == [AGAETIS_BYRJUN]


def test_a_candidate_the_album_does_not_have_is_refused(areas: Areas) -> None:
    with areas.client() as client:
        _ = _start(client, PASTEL_BLUES)
        library = areas.library.read_bytes()

        _assert_refused(
            client,
            {"action": "apply", "album": 1, "candidate": len(PASTEL_BLUES_CANDIDATES)},
            404,
            {"error": "candidate_not_found", "message": "The album has no candidate 3; it has 3."},
        )
        assert areas.library.read_bytes() == library
        assert files(areas.music) == {}


@pytest.mark.parametrize(
    "body",
    [
        {"action": "apply", "album": 1},
        {"action": "apply", "album": 1, "candidate": -1},
        {"action": "maybe", "album": 1},
        {"action": "as_is"},
        {"action": "as_is", "album": "1"},
    ],
)
def test_a_malformed_answer_is_refused(areas: Areas, body: dict[str, str | int]) -> None:
    with areas.client() as client:
        waiting = _start(client, PASTEL_BLUES)

        response = answer(client, body)

        assert response.status_code == 422, response.text
        assert current(client) == waiting


# Shutting down.


def test_the_app_shuts_down_within_seconds_while_an_import_waits(areas: Areas) -> None:
    """The waiting album is not imported, and the import ends: an import
    waiting for an answer would otherwise wait forever.
    """
    two = _albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    client = areas.client()
    with client:
        _ = _start(client, two)
        stopping = time.monotonic()
    shutdown = time.monotonic() - stopping

    status = current(client)

    assert shutdown < 3
    assert status is not None
    assert status.status == "stopped"
    assert [album.result for album in status.albums] == ["not_imported", "not_imported"]
    assert tracks(client) == LIBRARY
    assert files(areas.music) == {}


def test_shutting_down_keeps_an_album_already_answered(areas: Areas) -> None:
    two = _albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    client = areas.client()
    with client:
        _ = _start(client, two)
        _ = answer(client, {"action": "as_is", "album": 1})

    status = current(client)

    assert status is not None
    assert status.status == "stopped"
    assert [album.result for album in status.albums] == ["imported", "not_imported"]
    assert len(_music_files(areas)) == 2


def test_shutting_down_after_an_import_has_finished_leaves_it_finished(areas: Areas) -> None:
    client = areas.client()
    with client:
        _ = import_as_is(client, PASTEL_BLUES)

    status = current(client)

    assert status is not None
    assert status.status == "finished"
