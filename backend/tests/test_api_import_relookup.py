"""Looking a waiting album up again: a search by artist and album, a release
ID, and a rescan of its files, and the question's revision that guards an
apply answer. Each test runs the app's lifespan, as in
test_api_import_answers.py.
"""

import threading
import time
from dataclasses import replace
lazy from collections.abc import Iterator

import pytest

from beets_ui.models.imports import ImportRunning, ImportWaiting, RescanKept, SearchKept
from beets_ui.models.left_out import LeftOutFile
from tests.fake_releases import UNREACHABLE_ARTIST, UNREACHABLE_RELEASE_ID
from tests.fake_source import searches_open
from tests.importing import (
    LIBRARY_AS_READ,
    Areas,
    Offered,
    answer,
    answer_kept,
    current,
    files,
    import_as_is,
    offered,
    settle,
    start_waiting,
    status_of,
    tracks,
)
from tests.inbox_builder import InboxFile, build_inbox
from tests.seed import AGAETIS_BYRJUN, PASTEL_BLUES

AGAETIS_OFFERED = [Offered("Sigur Rós", "Ágætis byrjun", 1999, 2, 23.6, "FakeSource", "Smekkleysa")]
"""The Ágætis byrjun release, offered for the Pastel Blues files."""


def _waiting(status: object) -> ImportWaiting:
    assert isinstance(status, ImportWaiting), status
    return status


type _Body = dict[str, str | int]


def _search(artist: str, album: str) -> _Body:
    """A search, without the album it is for (:func:`_to`)."""
    return {"action": "search", "search_artist": artist, "search_album": album}


def _release_id(release_id: str) -> _Body:
    """A release ID, without the album it is for (:func:`_to`)."""
    return {"action": "release_id", "release_id": release_id}


def _to(waiting: ImportWaiting, body: _Body) -> _Body:
    """``body``, as an answer for the album ``waiting`` asks about."""
    return {**body, "album": waiting.question.album}


def test_a_search_replaces_the_candidates_with_what_it_finds(areas: Areas) -> None:
    with areas.client() as client:
        before = start_waiting(client, PASTEL_BLUES)

        accepted = answer(client, _to(before, _search("Sigur Rós", "Ágætis byrjun")))
        after = _waiting(settle(client))

        assert accepted.status_code == 202, accepted.text
        # While it looks up, the import runs and reports the question as it was.
        assert status_of(accepted) == ImportRunning(
            status="running",
            folder=PASTEL_BLUES,
            albums=[],
            left_out=[],
            looking_up=before.question,
            editing=None,
            saving=None,
        )
        assert (after.question.album, after.question.revision) == (before.question.album, 2)
        assert offered(after.question) == AGAETIS_OFFERED
        assert [c.origin for c in after.question.candidates] == ["search"]
        assert after.question.kept is None
        assert [c.origin for c in before.question.candidates] == ["lookup"] * 3


@pytest.mark.parametrize(
    "release_id",
    [
        "fake-agaetis-byrjun",
        "  https://fake.invalid/release/fake-agaetis-byrjun ",
    ],
)
def test_a_release_id_bare_or_as_a_link_offers_that_release(areas: Areas, release_id: str) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)

        after = _waiting(answer_kept(client, _to(waiting, _release_id(release_id))))

        assert after.question.revision == 2
        assert offered(after.question) == AGAETIS_OFFERED
        assert [c.origin for c in after.question.candidates] == ["release_id"]


@pytest.mark.parametrize(
    ("body", "kept"),
    [
        (
            _search("Nobody", "Nothing"),
            SearchKept(answer="search", reason="nothing_found", lookup_error=None),
        ),
        (
            _release_id("fake-no-such-release"),
            SearchKept(answer="release_id", reason="nothing_found", lookup_error=None),
        ),
        (
            _search(UNREACHABLE_ARTIST, "Away"),
            SearchKept(answer="search", reason="lookup_failed", lookup_error="ConnectionError"),
        ),
        (
            _release_id(UNREACHABLE_RELEASE_ID),
            SearchKept(answer="release_id", reason="lookup_failed", lookup_error="ConnectionError"),
        ),
    ],
)
def test_a_search_that_finds_nothing_or_fails_keeps_the_candidates_and_says_so(
    areas: Areas, body: _Body, kept: SearchKept
) -> None:
    with areas.client() as client:
        before = start_waiting(client, PASTEL_BLUES)

        after = _waiting(answer_kept(client, _to(before, body)))

        assert after.question.kept == kept
        assert after.question.model_copy(update={"kept": None}) == before.question
        # The candidates kept can still be applied.
        status = answer_kept(
            client, _to(before, {"action": "apply", "revision": 1, "candidate": 0})
        )
        assert status.status == "finished"


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (_search("", "Pastel Blues"), "blank_search"),
        (_search("Nina Simone", "  "), "blank_search"),
        (_release_id("not a release"), "invalid_release_id"),
        (_release_id("https://example.com/release/123"), "invalid_release_id"),
        (_release_id(" "), "invalid_release_id"),
    ],
)
def test_a_blank_search_or_an_unreadable_release_id_is_refused(
    areas: Areas, body: _Body, error: str
) -> None:
    with areas.client() as client:
        before = start_waiting(client, PASTEL_BLUES)

        response = answer(client, _to(before, body))

        assert response.status_code == 400, response.text
        assert response.json()["error"] == error
        assert current(client) == before


# The revision.


def test_applying_a_candidate_from_an_earlier_list_is_refused(areas: Areas) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        after = _waiting(answer_kept(client, _to(waiting, _search("Sigur Rós", "Ágætis byrjun"))))

        refused = answer(client, _to(waiting, {"action": "apply", "revision": 1, "candidate": 0}))

        assert refused.status_code == 409, refused.text
        assert refused.json() == {
            "error": "revision_not_current",
            "message": (
                "The album's candidates have changed since revision 1; they are at "
                "revision 2. Choose again."
            ),
        }
        assert current(client) == after
        assert files(areas.music) == {}
        assert tracks(client) == LIBRARY_AS_READ

        status = answer_kept(
            client, _to(waiting, {"action": "apply", "revision": 2, "candidate": 0})
        )

        assert status.status == "finished"
        assert tracks(client) == [
            *LIBRARY_AS_READ,
            ("Svefn-g-englar", "Sigur Rós", "Ágætis byrjun"),
            ("Starálfur", "Sigur Rós", "Ágætis byrjun"),
        ]


def test_adding_the_files_own_tags_as_they_were_before_a_rescan_is_refused(
    areas: Areas,
) -> None:
    song = InboxFile(
        "Retagged/01 Song.mp3", "mp3", title="Old Title", artist="Nobody", album="Demo"
    )
    build_inbox(areas.inbox, [song])
    with areas.client() as client:
        waiting = start_waiting(client, "Retagged")
        build_inbox(areas.inbox, [replace(song, title="New Title")])
        after = _waiting(answer_kept(client, _to(waiting, {"action": "rescan"})))

        refused = answer(client, _to(waiting, {"action": "as_is", "revision": 1}))

        assert refused.status_code == 409, refused.text
        assert refused.json()["error"] == "revision_not_current"
        assert current(client) == after
        assert tracks(client) == LIBRARY_AS_READ

        status = answer_kept(client, _to(waiting, {"action": "as_is", "revision": 2}))

        assert status.status == "finished"
        assert ("New Title", "Nobody", "Demo") in tracks(client)


def test_a_release_a_search_finds_lists_the_albums_it_would_duplicate(areas: Areas) -> None:
    """Each option's duplicates are worked out again with each revision."""
    with areas.client() as client:
        _ = import_as_is(client, AGAETIS_BYRJUN)
        waiting = start_waiting(client, PASTEL_BLUES)

        after = _waiting(answer_kept(client, _to(waiting, _search("Sigur Rós", "Ágætis byrjun"))))
        [found] = after.question.candidates
        refused = answer(client, _to(waiting, {"action": "apply", "revision": 2, "candidate": 0}))
        status = answer_kept(
            client,
            _to(
                waiting,
                {"action": "apply", "revision": 2, "candidate": 0, "duplicate_action": "keep_both"},
            ),
        )

        assert [(album.album_artist, album.album) for album in found.duplicates] == [
            ("Sigur Rós", "Ágætis byrjun")
        ]
        assert refused.status_code == 409, refused.text
        assert refused.json()["error"] == "duplicate_action_required"
        assert status.status == "finished"


# Rescanning.


def test_a_rescan_reads_the_files_again_and_looks_them_up_with_their_new_tags(
    areas: Areas,
) -> None:
    song = InboxFile("Retagged/01 Be My Husband.mp3", "mp3", title="Be My Husband")
    build_inbox(areas.inbox, [replace(song, artist=UNREACHABLE_ARTIST, album="Away")])
    with areas.client() as client:
        before = start_waiting(client, "Retagged")
        build_inbox(
            areas.inbox,
            [
                replace(song, artist="Nina Simone", album="Pastel Blues"),
                InboxFile("Retagged/cover.jpg", "not_audio"),
            ],
        )

        after = _waiting(answer_kept(client, _to(before, {"action": "rescan"})))

        assert (before.question.lookup_error, before.question.candidates) == ("ConnectionError", [])
        assert after.question.revision == 2
        assert after.question.lookup_error is None
        assert [(c.album, c.year, c.origin) for c in after.question.candidates] == [
            ("Pastel Blues", 1965, "lookup"),
            ("Pastel Blues", 2006, "lookup"),
            ("Little Girl Blue", 1959, "lookup"),
        ]
        assert after.question.left_out == [
            LeftOutFile(path="Retagged/cover.jpg", reason="not_audio")
        ]
        own = {tag.tag: tag.after for tag in after.question.own_tags.album_tags}
        assert (own["albumartist"], own["album"]) == ("Nina Simone", "Pastel Blues")


def test_a_rescan_that_finds_no_audio_keeps_the_album_waiting_as_it_was(areas: Areas) -> None:
    with areas.client() as client:
        before = start_waiting(client, PASTEL_BLUES)
        for path in (areas.inbox / PASTEL_BLUES).iterdir():
            if path.name != "cover.jpg":
                path.unlink()

        after = _waiting(answer_kept(client, _to(before, {"action": "rescan"})))

        assert after.question.kept == RescanKept(
            answer="rescan",
            reason="no_audio",
            left_out=[LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
        )
        assert after.question.model_copy(update={"kept": None}) == before.question


# Stopping.


@pytest.fixture
def searches_reopened() -> Iterator[None]:
    """Opens the fake source's searches when the test ends, if it holds them."""
    yield
    searches_open.set()


@pytest.mark.usefixtures("searches_reopened")
def test_shutting_down_while_a_search_runs_ends_the_import_once_it_finishes(
    areas: Areas,
) -> None:
    client = areas.client()
    with client:
        waiting = start_waiting(client, PASTEL_BLUES)
        searches_open.clear()
        accepted = answer(client, _to(waiting, _search("Sigur Rós", "Ágætis byrjun")))
        assert accepted.status_code == 202, accepted.text
        threading.Timer(0.5, searches_open.set).start()
        stopping = time.monotonic()
    shutdown = time.monotonic() - stopping

    status = current(client)

    # It waited for the search, which then found the album stopping.
    assert 0.4 < shutdown < 3
    assert status is not None
    assert status.status == "stopped"
    assert [album.result for album in status.albums] == ["not_imported"]
    assert files(areas.music) == {}
