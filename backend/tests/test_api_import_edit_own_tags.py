"""Editing a waiting album's own tags (the edit_own_tags answer), and adding
it with them (engineering/question-revisions.md#editing-the-files-own-tags). Each
test runs the app's lifespan, as in test_api_import_answers.py.

Pastel Blues is looked up in the fake metadata source (tests/conftest.py),
which offers it three releases.
"""

lazy from collections.abc import Mapping

import pytest
from pydantic import TypeAdapter
lazy from fastapi.testclient import TestClient

from beets_ui.library.sqlite import read_only_connection
from beets_ui.models.duplicates import AlbumName, DuplicateOutcome
from beets_ui.models.import_results import ImportedAlbum
from beets_ui.models.imports import ImportRunning, ImportWaiting
from beets_ui.models.left_out import LeftOutFile
from beets_ui.models.match_detail import NumberChange, TextChange
from tests.importing import (
    Areas,
    answer,
    answer_kept,
    answer_settled,
    current,
    files,
    music_files,
    settle,
    start_waiting,
    status_of,
)
from tests.inbox_builder import read_tags
from tests.library_builder import add_album
from tests.seed import PASTEL_BLUES
lazy from beets_ui.models.imports import AlbumQuestion

BE_MY_HUSBAND = f"{PASTEL_BLUES}/01 Be My Husband.flac"
NOBODY_KNOWS = f"{PASTEL_BLUES}/02 Nobody Knows You When You're Down and Out.mp3"

PASTEL_BLUES_COVER = [LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")]

EDITS: dict[str, object] = {
    "album_tags": {"albumartist": "Nina Simone Trio", "album": "Pastel Blues (Live)", "year": 1966},
    "tracks": {
        BE_MY_HUSBAND: {"title": "Be My Husband (Live)", "track": 2, "disc": 1},
        NOBODY_KNOWS: {"title": "Nobody Knows You", "track": 1, "disc": 1},
    },
}

_AlbumRows = TypeAdapter(list[tuple[str, str, int]])
_ItemRows = TypeAdapter(list[tuple[str, str, str, int, int, int]])


def _edit(question: AlbumQuestion, edits: Mapping[str, object]) -> dict[str, object]:
    return {
        "action": "edit_own_tags",
        "album": question.album,
        "revision": question.revision,
        **edits,
    }


def _edited(
    client: TestClient, question: AlbumQuestion, edits: Mapping[str, object]
) -> ImportWaiting:
    status = answer_settled(client, _edit(question, edits))
    assert isinstance(status, ImportWaiting), status
    return status


def _as_is(question: AlbumQuestion, **extra: str) -> dict[str, object]:
    return {"action": "as_is", "album": question.album, "revision": question.revision, **extra}


def _changes(question: AlbumQuestion) -> dict[str, tuple[str | None, str | None]]:
    return {tag.tag: (tag.before, tag.after) for tag in question.own_tags.album_tags if tag.changed}


def _stored(
    areas: Areas,
) -> tuple[list[tuple[str, str, int]], list[tuple[str, str, str, int, int, int]]]:
    """The library's albums, and the imported album's tracks (title, artist,
    album artist, year, disc and track), as it stores them.
    """
    with read_only_connection(areas.library) as conn:
        albums = _AlbumRows.validate_python(
            conn.execute("SELECT albumartist, album, year FROM albums ORDER BY id").fetchall()
        )
        items = _ItemRows.validate_python(
            conn.execute(
                "SELECT title, artist, albumartist, year, disc, track FROM items"
                " WHERE album_id IS NOT NULL ORDER BY track"
            ).fetchall()
        )
    return albums, items


def test_edits_show_in_the_files_own_tags_compared_with_the_files(areas: Areas) -> None:
    with areas.client() as client:
        before = start_waiting(client, PASTEL_BLUES).question

        accepted = answer(client, _edit(before, EDITS))
        after = settle(client)

        assert accepted.status_code == 202, accepted.text
        assert status_of(accepted) == ImportRunning(
            status="running",
            chosen=[PASTEL_BLUES],
            albums=[],
            left_out=[],
            looking_up=None,
            editing=before,
            saving=None,
        )
        assert isinstance(after, ImportWaiting), after
        question = after.question
        assert (question.album, question.revision) == (before.album, 2)
        assert _changes(question) == {
            "albumartist": ("Nina Simone", "Nina Simone Trio"),
            "album": ("Pastel Blues", "Pastel Blues (Live)"),
            "year": ("1965", "1966"),
        }
        [husband, nobody] = question.own_tags.files
        assert (husband.path, husband.disc, husband.track, husband.title) == (
            BE_MY_HUSBAND,
            NumberChange(before=None, after=1, changed=True),
            NumberChange(before=1, after=2, changed=True),
            TextChange(before="Be My Husband", after="Be My Husband (Live)", changed=True),
        )
        assert (nobody.track, nobody.title.after) == (
            NumberChange(before=2, after=1, changed=True),
            "Nobody Knows You",
        )
        assert husband.artist == TextChange(
            before="Nina Simone", after="Nina Simone", changed=False
        )
        # The candidates are not looked up again, and are unchanged.
        assert question.candidates == before.candidates
        assert question.own_tags_duplicates == []


def test_adding_with_edits_stores_them_in_the_library_and_the_copies(areas: Areas) -> None:
    inbox_before = files(areas.inbox)
    with areas.client() as client:
        question = _edited(client, start_waiting(client, PASTEL_BLUES).question, EDITS).question

        status = answer_kept(client, _as_is(question))

        assert status.status == "finished", status
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=[PASTEL_BLUES],
                tags="own_edited",
                edited=False,
                album_id=1,
                track_count=2,
                left_out=PASTEL_BLUES_COVER,
                duplicates=None,
            )
        ]
    albums, items = _stored(areas)
    assert albums == [("Nina Simone Trio", "Pastel Blues (Live)", 1966)]
    assert items == [
        ("Nobody Knows You", "Nina Simone", "Nina Simone Trio", 1966, 1, 1),
        ("Be My Husband (Live)", "Nina Simone", "Nina Simone Trio", 1966, 1, 2),
    ]
    copies = sorted(
        (tags.track, tags.disc, tags.title, tags.albumartist, tags.album, tags.year)
        for tags in (read_tags(path) for path in music_files(areas))
    )
    assert copies == [
        (1, 1, "Nobody Knows You", "Nina Simone Trio", "Pastel Blues (Live)", 1966),
        (2, 1, "Be My Husband (Live)", "Nina Simone Trio", "Pastel Blues (Live)", 1966),
    ]
    assert files(areas.inbox) == inbox_before


def test_editing_again_starts_from_the_edited_values(areas: Areas) -> None:
    with areas.client() as client:
        first = start_waiting(client, PASTEL_BLUES).question
        second = _edited(client, first, {"album_tags": {"album": "Blues"}}).question
        third = _edited(
            client, second, {"tracks": {BE_MY_HUSBAND: {"artist": "Nina", "track": None}}}
        ).question

        assert third.revision == 3
        # The files have no album artist, so it follows the track artists,
        # which now differ.
        assert _changes(third) == {
            "album": ("Pastel Blues", "Blues"),
            "albumartist": ("Nina Simone", "Various Artists"),
        }
        husband = third.own_tags.files[0]
        assert husband.artist == TextChange(before="Nina Simone", after="Nina", changed=True)
        assert husband.track == NumberChange(before=1, after=None, changed=True)
        _ = answer_settled(client, {"action": "stop", "album": third.album})


def test_edits_that_change_nothing_add_the_album_as_it_is(areas: Areas) -> None:
    with areas.client() as client:
        first = start_waiting(client, PASTEL_BLUES).question
        same = {"album_tags": {"album": "Pastel Blues"}, "tracks": {NOBODY_KNOWS: {"track": 2}}}
        question = _edited(client, first, same).question
        assert _changes(question) == {}
        assert not any(file.title.changed or file.track.changed for file in question.own_tags.files)

        status = answer_kept(client, _as_is(question))

    assert status.status == "finished", status
    [album] = status.albums
    assert isinstance(album, ImportedAlbum)
    assert album.tags == "own"


def test_edits_that_match_an_album_in_the_library_list_it_as_a_duplicate(areas: Areas) -> None:
    existing = add_album(areas.library, "Nina Simone", "Wild Is the Wind", ["Four Women"])
    with areas.client() as client:
        first = start_waiting(client, PASTEL_BLUES).question
        assert first.own_tags_duplicates == []

        question = _edited(client, first, {"album_tags": {"album": "Wild Is the Wind"}}).question

        assert [album.album_id for album in question.own_tags_duplicates] == [existing]
        refused = answer(client, _as_is(question))
        assert refused.status_code == 409, refused.text
        assert refused.json()["error"] == "duplicate_action_required"

        status = answer_kept(client, _as_is(question, duplicate_action="keep_both"))

    assert status.status == "finished", status
    [album] = status.albums
    assert isinstance(album, ImportedAlbum)
    assert album.tags == "own_edited"
    assert album.duplicates == DuplicateOutcome(
        action="keep_both",
        albums=[AlbumName(album_id=existing, album_artist="Nina Simone", album="Wild Is the Wind")],
    )


@pytest.mark.parametrize(
    ("edits", "status", "code"),
    [
        ({"album_tags": {"albumartist": " "}}, 400, "blank_tag"),
        ({"album_tags": {"album": ""}}, 400, "blank_tag"),
        ({"tracks": {BE_MY_HUSBAND: {"title": ""}}}, 400, "blank_tag"),
        ({"tracks": {BE_MY_HUSBAND: {"artist": "  "}}}, 400, "blank_tag"),
        ({"album_tags": {"year": 0}}, 400, "invalid_number"),
        ({"tracks": {BE_MY_HUSBAND: {"track": -1}}}, 400, "invalid_number"),
        ({"tracks": {NOBODY_KNOWS: {"disc": 0}}}, 400, "invalid_number"),
        ({"album_tags": {"year": 10000}}, 400, "invalid_number"),
        ({"album_tags": {"year": 10**20}}, 400, "invalid_number"),
        ({"tracks": {BE_MY_HUSBAND: {"track": 65536}}}, 400, "invalid_number"),
        ({"tracks": {NOBODY_KNOWS: {"disc": 65536}}}, 400, "invalid_number"),
        ({"tracks": {f"{PASTEL_BLUES}/cover.jpg": {"title": "Cover"}}}, 404, "track_not_found"),
    ],
)
def test_refused_edits_change_nothing(
    areas: Areas, edits: Mapping[str, object], status: int, code: str
) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)

        refused = answer(client, _edit(waiting.question, edits))

        assert refused.status_code == status, refused.text
        assert refused.json()["error"] == code
        assert current(client) == waiting


def test_edits_to_an_earlier_revision_are_refused(areas: Areas) -> None:
    with areas.client() as client:
        first = start_waiting(client, PASTEL_BLUES).question
        waiting = _edited(client, first, {"album_tags": {"album": "Blues"}})

        refused = answer(client, _edit(first, {"album_tags": {"year": 1970}}))
        stale_add = answer(client, _as_is(first))

        assert refused.status_code == 409, refused.text
        assert refused.json()["error"] == "revision_not_current"
        assert stale_add.json()["error"] == "revision_not_current"
        assert current(client) == waiting


def test_skipping_discards_edits(areas: Areas) -> None:
    with areas.client() as client:
        question = _edited(client, start_waiting(client, PASTEL_BLUES).question, EDITS).question
        skipped = answer_settled(client, {"action": "skip", "album": question.album})
        assert skipped.status == "finished", skipped

        again = start_waiting(client, PASTEL_BLUES).question

        assert _changes(again) == {}
        assert [file.title.after for file in again.own_tags.files] == [
            "Be My Husband",
            "Nobody Knows You When You're Down and Out",
        ]
        _ = answer_settled(client, {"action": "stop", "album": again.album})


def test_a_rescan_discards_edits(areas: Areas) -> None:
    with areas.client() as client:
        question = _edited(client, start_waiting(client, PASTEL_BLUES).question, EDITS).question

        rescanned = answer_settled(client, {"action": "rescan", "album": question.album})

        assert isinstance(rescanned, ImportWaiting), rescanned
        assert _changes(rescanned.question) == {}
        _ = answer_settled(client, {"action": "stop", "album": question.album})
