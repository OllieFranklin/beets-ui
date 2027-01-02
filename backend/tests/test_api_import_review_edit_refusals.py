"""Edits an album can't be kept with in its review: each is refused with its
code, before anything is written. Edits that are saved are in
test_api_import_review_edits.py.
"""

import pytest

from tests import fake_source
from tests.importing import (
    PASTEL_BLUES_COPIES,
    Areas,
    add_as_is_for_review,
    answer,
    answer_settled,
    current,
    files,
    reviewing,
    start_waiting,
)
from tests.seed import PASTEL_BLUES

FIRST, SECOND = PASTEL_BLUES_COPIES


@pytest.mark.parametrize(
    ("edits", "status_code", "error", "message"),
    [
        (
            {"album_tags": {"colour": "blue"}},
            400,
            "tag_not_editable",
            "The tag 'colour' can't be edited on the album.",
        ),
        (
            {"album_tags": {"mb_albumid": "another"}},
            400,
            "tag_not_editable",
            "The tag 'mb_albumid' can't be edited on the album.",
        ),
        (
            {"tracks": {FIRST: {"lyrics": "La la"}}},
            400,
            "tag_not_editable",
            f"The tag 'lyrics' can't be edited on the track of {FIRST!r}.",
        ),
        (
            # An album's tag is edited for the whole album.
            {"tracks": {FIRST: {"year": 1965}}},
            400,
            "tag_not_editable",
            f"The tag 'year' can't be edited on the track of {FIRST!r}.",
        ),
        (
            {"album_tags": {"title": "One title"}},
            400,
            "tag_not_editable",
            "The tag 'title' can't be edited on the album.",
        ),
        (
            {"album_tags": {"year": "1965"}},
            400,
            "invalid_value",
            "The year of the album must be a whole number from 1 to 9999, or null.",
        ),
        (
            {"album_tags": {"month": 13}},
            400,
            "invalid_value",
            "The month of the album must be a whole number from 1 to 12, or null.",
        ),
        (
            {"album_tags": {"year": True}},
            400,
            "invalid_value",
            "The year of the album must be a whole number from 1 to 9999, or null.",
        ),
        (
            {"album_tags": {"label": 5}},
            400,
            "invalid_value",
            "The label of the album must be text, or null.",
        ),
        (
            {"album_tags": {"genres": "Jazz"}},
            400,
            "invalid_value",
            "The genres of the album must be a list of texts, or null.",
        ),
        (
            {"album_tags": {"comp": 1}},
            400,
            "invalid_value",
            "The comp of the album must be true or false, or null.",
        ),
        (
            {"tracks": {SECOND: {"rg_track_gain": 200.5}}},
            400,
            "invalid_value",
            (
                f"The rg_track_gain of the track of {SECOND!r} must be a number from -128 to "
                "127, or null."
            ),
        ),
        (
            {"album_tags": {"album": " "}},
            400,
            "blank_tag",
            "The album of the album can't be blank.",
        ),
        (
            {"album_tags": {"albumartist": None}},
            400,
            "blank_tag",
            "The albumartist of the album can't be blank.",
        ),
        (
            {"tracks": {FIRST: {"title": None}}},
            400,
            "blank_tag",
            f"The title of the track of {FIRST!r} can't be blank.",
        ),
        (
            {"tracks": {FIRST: {"artist": ""}}},
            400,
            "blank_tag",
            f"The artist of the track of {FIRST!r} can't be blank.",
        ),
        (
            # With an edit that could be saved, which is not either.
            {
                "album_tags": {"label": "Philips"},
                "tracks": {"Nina Simone/other.flac": {"title": "Other"}},
            },
            404,
            "track_not_found",
            "The album has no track from the file 'Nina Simone/other.flac'.",
        ),
    ],
)
def test_edits_that_cannot_be_saved_are_refused_and_change_nothing(
    areas: Areas, edits: dict[str, object], status_code: int, error: str, message: str
) -> None:
    with areas.client() as client:
        waiting = add_as_is_for_review(client, PASTEL_BLUES)
        library, music = areas.library.read_bytes(), files(areas.music)

        response = answer(client, {"action": "keep", "album": waiting.review.album, **edits})

        assert response.status_code == status_code, response.text
        assert response.json() == {"error": error, "message": message}
        assert current(client) == waiting
        assert areas.library.read_bytes() == library
        assert files(areas.music) == music


def test_edits_while_a_copy_cannot_be_read_are_refused_but_the_album_can_be_kept(
    areas: Areas,
) -> None:
    spoiled = areas.music / FIRST
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        fake_source.spoil_when_written[spoiled.name] = [spoiled]
        try:
            review = reviewing(
                client,
                {"action": "apply", "album": waiting.question.album, "revision": 1, "candidate": 0},
            ).review
        finally:
            fake_source.spoil_when_written.clear()
        before, music = current(client), files(areas.music)

        response = answer(
            client,
            {"action": "keep", "album": review.album, "album_tags": {"label": "Verve"}},
        )

        assert response.status_code == 409, response.text
        assert response.json() == {
            "error": "copy_unreadable",
            "message": f"The copy {FIRST!r} can't be read, so the album's tags can't be edited.",
        }
        assert current(client) == before
        assert files(areas.music) == music
        kept = answer_settled(client, {"action": "keep", "album": review.album})
        assert kept.status == "finished"


def test_a_value_that_is_no_tag_at_all_is_malformed(areas: Areas) -> None:
    with areas.client() as client:
        waiting = add_as_is_for_review(client, PASTEL_BLUES)

        response = answer(
            client,
            {"action": "keep", "album": waiting.review.album, "album_tags": {"label": {"a": 1}}},
        )

        assert response.status_code == 422, response.text
        assert current(client) == waiting
