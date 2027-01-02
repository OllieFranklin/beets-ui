"""Adding an album with edits to its own tags also sets the tags that follow
from the edited ones, which Beets would otherwise write from the files or fill
from the first track (engineering/question-revisions.md#editing-the-files-own-tags).
Each test runs the app's lifespan, as in test_api_import_answers.py.
"""

lazy from collections.abc import Mapping

import pytest
lazy from fastapi.testclient import TestClient

from tests.importing import Areas, answer_settled, music_files, start_waiting
from tests.inbox_builder import FileTags, InboxFile, build_inbox, read_tags
from tests.seed import PASTEL_BLUES

VARIOUS = "Various"
"""An album with no album artist tag and a different artist on each track."""

DATED = "Dated"
"""An album whose files are dated 1994-08-22."""


def _add_edited(client: TestClient, folder: str, edits: Mapping[str, object]) -> None:
    question = start_waiting(client, folder).question
    waiting = answer_settled(
        client,
        {"action": "edit_own_tags", "album": question.album, "revision": question.revision}
        | dict(edits),
    )
    assert waiting.status == "waiting", waiting
    question = waiting.question
    done = answer_settled(
        client, {"action": "as_is", "album": question.album, "revision": question.revision}
    )
    assert done.status == "finished", done


def _copies(areas: Areas) -> dict[str, FileTags]:
    """The copies' tags, by their paths in the music folder."""
    return {
        path.relative_to(areas.music).as_posix(): read_tags(path) for path in music_files(areas)
    }


def _build_various(areas: Areas) -> None:
    build_inbox(
        areas.inbox / VARIOUS,
        [
            InboxFile("01 One.mp3", "mp3", title="One", artist="Alice", album="Mixed", track=1),
            InboxFile("02 Two.mp3", "mp3", title="Two", artist="Bob", album="Mixed", track=2),
        ],
    )


def test_an_edited_album_artist_is_stored_as_the_album_artists(areas: Areas) -> None:
    with areas.client() as client:
        _add_edited(client, PASTEL_BLUES, {"album_tags": {"albumartist": "Nina Simone Trio"}})

    copies = _copies(areas)
    assert {path.split("/")[0] for path in copies} == {"Nina Simone Trio"}
    assert {(tags.albumartist, tuple(tags.albumartists)) for tags in copies.values()} == {
        ("Nina Simone Trio", ("Nina Simone Trio",))
    }


def test_various_artists_edited_in_a_title_keep_the_various_artists_name(areas: Areas) -> None:
    _build_various(areas)
    with areas.client() as client:
        _add_edited(client, VARIOUS, {"tracks": {f"{VARIOUS}/01 One.mp3": {"title": "One (Edit)"}}})

    copies = _copies(areas)
    assert sorted(copies) == [
        "Compilations/Mixed/01 One (Edit).mp3",
        "Compilations/Mixed/02 Two.mp3",
    ]
    assert {
        (tags.albumartist, tuple(tags.albumartists), tags.comp) for tags in copies.values()
    } == {("Various Artists", ("Various Artists",), True)}


def test_an_album_artist_given_to_various_artists_files_it_under_that_artist(
    areas: Areas,
) -> None:
    _build_various(areas)
    with areas.client() as client:
        _add_edited(client, VARIOUS, {"album_tags": {"albumartist": "Alice"}})

    copies = _copies(areas)
    assert sorted(copies) == ["Alice/Mixed/01 One.mp3", "Alice/Mixed/02 Two.mp3"]
    assert {
        (tags.albumartist, tuple(tags.albumartists), tags.comp) for tags in copies.values()
    } == {("Alice", ("Alice",), False)}


@pytest.mark.parametrize(
    ("edits", "date"),
    [
        pytest.param({"album_tags": {"year": 1995}}, (1995, 0, 0), id="year changed"),
        pytest.param({"album_tags": {"year": None}}, (0, 0, 0), id="year cleared"),
        pytest.param(
            {"album_tags": {"year": 1994, "album": "Dated (Remaster)"}},
            (1994, 8, 22),
            id="year unchanged",
        ),
    ],
)
def test_a_changed_year_drops_the_files_month_and_day(
    areas: Areas, edits: Mapping[str, object], date: tuple[int, int, int]
) -> None:
    build_inbox(
        areas.inbox / DATED,
        [
            InboxFile(
                f"0{track} Song {track}.mp3",
                "mp3",
                title=f"Song {track}",
                artist="Dater",
                album="Dated",
                track=track,
                year=1994,
                month=8,
                day=22,
            )
            for track in (1, 2)
        ],
    )
    with areas.client() as client:
        _add_edited(client, DATED, edits)

    assert {(tags.year, tags.month, tags.day) for tags in _copies(areas).values()} == {date}
