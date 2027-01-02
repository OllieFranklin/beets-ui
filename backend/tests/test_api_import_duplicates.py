"""Albums already in the library: listed on each option of the question, and
replaced or kept beside, as the answer decides. Each test runs the app's
lifespan (``with client``), as in test_api_import_answers.py.

Albums are looked up in the fake metadata source (tests/conftest.py). For
Pastel Blues it offers two releases titled Pastel Blues, and Little Girl Blue.
"""

from datetime import UTC, datetime, timedelta

import pytest
lazy from fastapi.testclient import TestClient

from beets_ui.models.duplicates import AlbumName, DuplicateOutcome, ExistingAlbum
from beets_ui.models.import_results import ImportedAlbum, SkippedAlbum
from beets_ui.models.imports import ImportFailed, ImportWaiting
from beets_ui.models.left_out import LeftOutFile
from tests.importing import (
    LIBRARY_AS_READ,
    PASTEL_BLUES_COPIES,
    Areas,
    Held,
    album_count,
    answer,
    answer_kept,
    current,
    files,
    import_as_is,
    interrupted_album,
    settle,
    start_and_hold,
    start_waiting,
    tracks,
)
from tests.library_builder import add_album
from tests.seed import PASTEL_BLUES

CLOSE_MATCH = 0
EXPANDED = 1
LITTLE_GIRL_BLUE = 2

PASTEL_BLUES_COVER = [LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")]

IMPORTED_ONCE = AlbumName(album_id=1, album_artist="Nina Simone", album="Pastel Blues")
"""The Pastel Blues album the first import adds, with its files' own tags."""

PASTEL_BLUES_AS_READ = [
    ("Be My Husband", "Nina Simone", "Pastel Blues"),
    ("Nobody Knows You When You're Down and Out", "Nina Simone", "Pastel Blues"),
]
"""Pastel Blues' tracks with its files' own tags, as ``tracks`` reads them."""


def _import_twice(client: TestClient) -> ImportWaiting:
    """Import Pastel Blues with its files' own tags, then start importing it
    again, and return the second import once it waits.
    """
    _ = import_as_is(client, PASTEL_BLUES)
    return start_waiting(client, PASTEL_BLUES)


def test_an_album_already_in_the_library_is_listed_on_the_options_that_would_duplicate_it(
    areas: Areas,
) -> None:
    with areas.client() as client:
        before = datetime.now(UTC)
        waiting = _import_twice(client)

    question = waiting.question
    [existing] = question.own_tags_duplicates
    assert existing == ExistingAlbum(
        album_id=1,
        album_artist="Nina Simone",
        album="Pastel Blues",
        year=1965,
        track_count=2,
        formats=["FLAC", "MP3"],
        added=existing.added,
    )
    assert existing.added is not None
    # Beets stores when it was added to within a second.
    assert before - timedelta(seconds=1) <= existing.added <= datetime.now(UTC)
    # Shown beside the album being imported, whose files are FLAC and MP3 too.
    assert question.formats == ["FLAC", "MP3"]
    duplicates = [candidate.duplicates for candidate in question.candidates]
    # Both releases titled Pastel Blues would duplicate it; Little Girl Blue would not.
    assert duplicates == [[existing], [existing], []]


def test_an_album_not_in_the_library_has_no_duplicates(areas: Areas) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)

    assert waiting.question.own_tags_duplicates == []
    assert [candidate.duplicates for candidate in waiting.question.candidates] == [[], [], []]


def test_finding_duplicates_while_the_album_waits_writes_nothing(areas: Areas) -> None:
    with areas.client() as client:
        _ = import_as_is(client, PASTEL_BLUES)
        library = areas.library.read_bytes()
        music = files(areas.music)

        waiting = start_waiting(client, PASTEL_BLUES)

        assert waiting.question.own_tags_duplicates != []
        assert areas.library.read_bytes() == library
        assert files(areas.music) == music


def test_replace_leaves_only_the_new_album_and_deletes_the_old_albums_files(
    areas: Areas,
) -> None:
    with areas.client() as client:
        waiting = _import_twice(client)
        # The release spells the apostrophe differently, so the old album's
        # second file has a path the new album's does not.
        old_copies = files(areas.music)

        status = answer_kept(
            client,
            {
                "action": "apply",
                "album": waiting.question.album,
                "revision": 1,
                "candidate": CLOSE_MATCH,
                "duplicate_action": "replace",
            },
        )

        assert status.status == "finished"
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=[PASTEL_BLUES],
                tags="candidate",
                edited=False,
                album_id=2,
                track_count=2,
                left_out=PASTEL_BLUES_COVER,
                duplicates=DuplicateOutcome(action="replace", albums=[IMPORTED_ONCE]),
            )
        ]
        assert album_count(areas.library) == 1
        assert tracks(client) == [
            *LIBRARY_AS_READ,
            ("Be My Husband", "Nina Simone", "Pastel Blues"),
            ("Nobody Knows You When You\u2019re Down and Out", "Nina Simone", "Pastel Blues"),
        ]
    music = files(areas.music)
    assert sorted(path for path, kind in music.items() if kind != "folder") == [
        "Nina Simone/Pastel Blues/01 Be My Husband.flac",
        "Nina Simone/Pastel Blues/02 Nobody Knows You When You\u2019re Down and Out.mp3",
    ]
    assert PASTEL_BLUES_COPIES[1] in old_copies


def test_keep_both_adds_the_album_beside_the_one_already_in_the_library(areas: Areas) -> None:
    with areas.client() as client:
        waiting = _import_twice(client)
        old_copies = files(areas.music)

        status = answer_kept(
            client,
            {
                "action": "as_is",
                "album": waiting.question.album,
                "revision": 1,
                "duplicate_action": "keep_both",
            },
        )

        assert status.status == "finished"
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=[PASTEL_BLUES],
                tags="own",
                edited=False,
                album_id=2,
                track_count=2,
                left_out=PASTEL_BLUES_COVER,
                duplicates=DuplicateOutcome(action="keep_both", albums=[IMPORTED_ONCE]),
            )
        ]
        assert album_count(areas.library) == 2
        assert sorted(tracks(client)).count(PASTEL_BLUES_AS_READ[0]) == 2
    music = files(areas.music)
    # The old album's files are untouched; Beets gives the new copies other names.
    assert all(music[path] == digest for path, digest in old_copies.items())
    assert len([kind for kind in music.values() if kind != "folder"]) == 4


def _assert_refused(
    client: TestClient, areas: Areas, body: dict[str, str | int], error: dict[str, str]
) -> None:
    before = current(client)
    library = areas.library.read_bytes()
    music = files(areas.music)

    response = answer(client, body)

    assert response.status_code == 409, response.text
    assert response.json() == error
    assert current(client) == before
    assert areas.library.read_bytes() == library
    assert files(areas.music) == music


@pytest.mark.parametrize(
    "body",
    [
        {"action": "as_is", "revision": 1},
        {"action": "apply", "revision": 1, "candidate": CLOSE_MATCH},
    ],
    ids=["own tags", "candidate"],
)
def test_an_answer_without_a_duplicate_action_when_there_are_duplicates_is_refused(
    areas: Areas, body: dict[str, str | int]
) -> None:
    with areas.client() as client:
        waiting = _import_twice(client)

        _assert_refused(
            client,
            areas,
            {**body, "album": waiting.question.album},
            {
                "error": "duplicate_action_required",
                "message": (
                    "The library already has an album this option duplicates. "
                    "Give duplicate_action: replace or keep_both, or skip the album."
                ),
            },
        )


@pytest.mark.parametrize(
    "library",
    ["without the album", "with the album"],
)
@pytest.mark.parametrize("duplicate_action", ["replace", "keep_both"])
def test_a_duplicate_action_when_there_are_no_duplicates_is_refused(
    areas: Areas, library: str, duplicate_action: str
) -> None:
    """With the album in the library, Little Girl Blue is an option without
    duplicates.
    """
    with areas.client() as client:
        if library == "with the album":
            waiting = _import_twice(client)
            body: dict[str, str | int] = {
                "action": "apply",
                "revision": 1,
                "candidate": LITTLE_GIRL_BLUE,
            }
        else:
            waiting = start_waiting(client, PASTEL_BLUES)
            body = {"action": "as_is", "revision": 1}

        _assert_refused(
            client,
            areas,
            {**body, "album": waiting.question.album, "duplicate_action": duplicate_action},
            {
                "error": "duplicate_action_not_needed",
                "message": (
                    "The library has no album this option duplicates, so it takes no "
                    "duplicate_action."
                ),
            },
        )


def test_skip_leaves_an_album_with_duplicates_out(areas: Areas) -> None:
    with areas.client() as client:
        waiting = _import_twice(client)
        before = tracks(client)

        status = answer_kept(client, {"action": "skip", "album": waiting.question.album})

        assert status.status == "finished"
        assert [album.result for album in status.albums] == ["skipped"]
        assert tracks(client) == before


def test_an_album_added_to_the_library_after_the_question_is_skipped_as_a_duplicate(
    areas: Areas,
) -> None:
    """Beets finds an album the answer did not decide about, so the album is
    skipped rather than guessed at.
    """
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        assert waiting.question.own_tags_duplicates == []
        added = add_album(areas.library, "Nina Simone", "Pastel Blues", ["Sinnerman"])
        before = tracks(client)

        status = answer_kept(
            client, {"action": "as_is", "album": waiting.question.album, "revision": 1}
        )

        assert status.status == "finished"
        assert status.albums == [
            SkippedAlbum(
                result="skipped_duplicate", folders=[PASTEL_BLUES], left_out=PASTEL_BLUES_COVER
            )
        ]
        assert tracks(client) == before
        assert album_count(areas.library) == 1
    assert added == 1
    assert files(areas.music) == {}


def test_an_album_added_after_the_question_beside_one_decided_about_is_skipped(
    areas: Areas,
) -> None:
    with areas.client() as client:
        waiting = _import_twice(client)
        _ = add_album(areas.library, "Nina Simone", "Pastel Blues", ["Sinnerman"])
        music = files(areas.music)

        status = answer_kept(
            client,
            {
                "action": "as_is",
                "album": waiting.question.album,
                "revision": 1,
                "duplicate_action": "replace",
            },
        )

        assert status.status == "finished"
        assert [album.result for album in status.albums] == ["skipped_duplicate"]
        assert album_count(areas.library) == 2
    assert files(areas.music) == music


def test_saving_interrupted_after_the_old_album_was_removed_reports_it_replaced(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Beets removes the album being replaced before it copies the new one's
    files. The cleanup removes the new album too, and says the old one's files
    are gone.
    """
    with areas.client() as client:
        _ = import_as_is(client, PASTEL_BLUES)
    held = Held(monkeypatch, "copied")
    stopped = start_and_hold(areas, held, PASTEL_BLUES, duplicate_action="replace")

    with areas.client() as client:
        interrupted = interrupted_album(client)
        remaining = tracks(client)
    held.release()
    _ = settle(stopped)

    assert interrupted.cleanup == "done"
    assert interrupted.replaced == [IMPORTED_ONCE]
    assert album_count(areas.library) == 0
    assert all(track not in remaining for track in PASTEL_BLUES_AS_READ)
    assert [path for path, kind in files(areas.music).items() if kind != "folder"] == []


def test_an_import_failing_after_the_old_album_was_removed_reports_it_replaced(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    with areas.client() as client:
        _ = import_as_is(client, PASTEL_BLUES)
    held = Held(monkeypatch, "copied")
    stopped = start_and_hold(areas, held, PASTEL_BLUES, duplicate_action="replace")

    held.release()
    ended = settle(stopped)

    assert isinstance(ended, ImportFailed)
    assert ended.interrupted is not None
    assert ended.interrupted.cleanup == "done"
    assert ended.interrupted.replaced == [IMPORTED_ONCE]
    assert album_count(areas.library) == 0
