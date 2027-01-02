"""POST /api/import/answer: answers that are refused, each leaving the
import as it was. Each test runs the app's lifespan, as in
test_api_import_answers.py.
"""

import pytest
lazy from fastapi.testclient import TestClient

from beets_ui.models.imports import ImportReviewing, ImportWaiting
from tests.importing import (
    LIBRARY_AS_READ,
    Areas,
    albums_folder,
    answer,
    answer_kept,
    answer_settled,
    current,
    files,
    import_as_is,
    start_waiting,
    tracks,
)
from tests.seed import (
    AGAETIS_BYRJUN,
    PASTEL_BLUES,
)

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
            {"action": "as_is", "album": 1, "revision": 1},
            409,
            {"error": "not_waiting", "message": "No import is waiting for an answer."},
        )
        assert current(client) is None


def test_an_answer_after_the_import_has_finished_is_refused(areas: Areas) -> None:
    with areas.client() as client:
        _ = import_as_is(client, PASTEL_BLUES)

        _assert_refused(
            client,
            {"action": "as_is", "album": 1, "revision": 1},
            409,
            {"error": "not_waiting", "message": "No import is waiting for an answer."},
        )
    assert tracks(areas.client()) == [
        *LIBRARY_AS_READ,
        ("Be My Husband", "Nina Simone", "Pastel Blues"),
        ("Nobody Knows You When You're Down and Out", "Nina Simone", "Pastel Blues"),
    ]


_FIELDS: dict[str, dict[str, str | int]] = {
    "apply": {"revision": 1, "candidate": 0},
    "as_is": {"revision": 1},
    "search": {"search_artist": "Nina Simone", "search_album": "Pastel Blues"},
    "release_id": {"release_id": "fake-pastel-blues"},
}
"""What each answer needs besides its action and album."""


@pytest.mark.parametrize(
    "action", ["apply", "as_is", "skip", "stop", "search", "release_id", "rescan"]
)
def test_an_answer_for_an_album_that_is_not_waiting_is_refused(areas: Areas, action: str) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        first = start_waiting(client, two).question.album
        second = answer_kept(client, {"action": "as_is", "album": first, "revision": 1})
        body: dict[str, str | int] = {"action": action, "album": first, **_FIELDS.get(action, {})}

        _assert_refused(
            client,
            body,
            409,
            {
                "error": "album_not_current",
                "message": f"Album {first} is not waiting for an answer; album {first + 1} is.",
            },
        )
        assert isinstance(second, ImportWaiting)


def test_an_answer_meant_for_an_earlier_import_is_refused(areas: Areas) -> None:
    """Album numbers count across imports: a page still showing the first
    import's album cannot answer the next import's first album.
    """
    with areas.client() as client:
        first = start_waiting(client, PASTEL_BLUES)
        _ = answer_kept(client, {"action": "stop", "album": first.question.album})
        second = start_waiting(client, AGAETIS_BYRJUN)

        _assert_refused(
            client,
            {"action": "apply", "album": first.question.album, "revision": 1, "candidate": 0},
            409,
            {
                "error": "album_not_current",
                "message": (
                    f"Album {first.question.album} is not waiting for an answer; "
                    f"album {second.question.album} is."
                ),
            },
        )
        assert second.question.album == first.question.album + 1
        assert second.question.folders == [AGAETIS_BYRJUN]


def test_a_candidate_the_album_does_not_have_is_refused(areas: Areas) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        library = areas.library.read_bytes()

        _assert_refused(
            client,
            {
                "action": "apply",
                "album": waiting.question.album,
                "revision": 1,
                "candidate": len(waiting.question.candidates),
            },
            404,
            {"error": "candidate_not_found", "message": "The album has no candidate 3; it has 3."},
        )
        assert areas.library.read_bytes() == library
        assert files(areas.music) == {}


@pytest.mark.parametrize(
    "body",
    [
        {"action": "apply", "album": 1, "revision": 1},
        {"action": "apply", "album": 1, "revision": 1, "candidate": -1},
        {"action": "maybe", "album": 1},
        {"action": "as_is"},
        {"action": "as_is", "album": "1", "revision": 1},
        {"action": "search", "album": 1, "search_artist": "Nina Simone"},
        {"action": "release_id", "album": 1},
    ],
)
def test_a_malformed_answer_is_refused(areas: Areas, body: dict[str, str | int]) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)

        response = answer(client, body)

        assert response.status_code == 422, response.text
        assert current(client) == waiting


# Answers about a review, and answers to a question while a review waits.


@pytest.mark.parametrize("action", ["keep", "remove"])
def test_a_review_answer_while_a_question_waits_is_refused(areas: Areas, action: str) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        library = areas.library.read_bytes()

        _assert_refused(
            client,
            {"action": action, "album": waiting.question.album},
            409,
            {
                "error": "not_reviewing",
                "message": (
                    "No album is waiting in its review: the album waiting has not been added yet."
                ),
            },
        )
        assert areas.library.read_bytes() == library


@pytest.mark.parametrize("action", ["apply", "as_is", "skip", "search", "release_id", "rescan"])
def test_a_question_answer_while_an_album_is_under_review_is_refused(
    areas: Areas, action: str
) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        album = waiting.question.album
        reviewing = answer_settled(client, {"action": "as_is", "album": album, "revision": 1})
        music = files(areas.music)

        _assert_refused(
            client,
            {"action": action, "album": album, **_FIELDS.get(action, {})},
            409,
            {
                "error": "review_waiting",
                "message": (
                    "The album waiting is in the library already, in its review: "
                    "keep it or remove it."
                ),
            },
        )
        assert isinstance(reviewing, ImportReviewing)
        assert files(areas.music) == music


@pytest.mark.parametrize("action", ["keep", "remove"])
def test_a_review_answer_for_an_album_not_under_review_is_refused(
    areas: Areas, action: str
) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        first = start_waiting(client, two)
        _ = answer_kept(client, {"action": "as_is", "album": first.question.album, "revision": 1})
        number = first.question.album
        second = answer_settled(client, {"action": "as_is", "album": number + 1, "revision": 1})
        music = files(areas.music)

        _assert_refused(
            client,
            {"action": action, "album": number},
            409,
            {
                "error": "album_not_current",
                "message": f"Album {number} is not waiting for an answer; album {number + 1} is.",
            },
        )
        assert isinstance(second, ImportReviewing)
        assert files(areas.music) == music
