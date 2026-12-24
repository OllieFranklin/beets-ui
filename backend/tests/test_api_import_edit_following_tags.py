"""Adding an album with edits to its own tags also sets the tags that follow
from the edited ones, which Beets would otherwise write from the files or fill
from the first track (engineering/question-revisions.md#editing-the-files-own-tags).
Each test runs the app's lifespan, as in test_api_import_answers.py.
"""

lazy from collections.abc import Mapping

import pytest
lazy from fastapi.testclient import TestClient

from beets_ui.models.import_results import ImportedAlbum
from tests.importing import Areas, answer_kept, answer_settled, files, music_files, start_waiting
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
    done = answer_kept(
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


ALICE_ID, BOB_ID = "a11ce000-0000-4000-8000-000000000001", "b0b00000-0000-4000-8000-000000000002"


def _build_various_with_ids(areas: Areas, **album_artists: str) -> None:
    """The various-artists album, with each artist's MusicBrainz ID, and the
    album artist of each file given in ``album_artists``, by title.
    """
    build_inbox(
        areas.inbox / VARIOUS,
        [
            InboxFile(
                f"0{track} {title}.mp3",
                "mp3",
                title=title,
                artist=artist,
                album="Mixed",
                track=track,
                other={
                    "mb_artistid": artist_id,
                    "mb_artistids": [artist_id],
                    **(
                        {
                            "albumartist": album_artists[title],
                            "albumartists": [album_artists[title]],
                        }
                        if title in album_artists
                        else {}
                    ),
                },
            )
            for track, title, artist, artist_id in (
                (1, "One", "Alice", ALICE_ID),
                (2, "Two", "Bob", BOB_ID),
            )
        ],
    )


@pytest.mark.parametrize(
    "edits",
    [
        pytest.param({"tracks": {f"{VARIOUS}/01 One.mp3": {"title": "Uno"}}}, id="title edited"),
        pytest.param({"album_tags": {"albumartist": "Carol"}}, id="album artist edited"),
    ],
)
def test_no_track_artists_id_becomes_the_album_artists(
    areas: Areas, edits: Mapping[str, object]
) -> None:
    _build_various_with_ids(areas)
    with areas.client() as client:
        _add_edited(client, VARIOUS, edits)

    assert {
        (tags.mb_albumartistid, tuple(tags.mb_albumartistids)) for tags in _copies(areas).values()
    } == {("", ())}


def test_album_artists_that_differ_by_file_all_become_the_one_stored(areas: Areas) -> None:
    _build_various_with_ids(areas, One="Alice", Two="Bob")
    with areas.client() as client:
        _add_edited(client, VARIOUS, {"tracks": {f"{VARIOUS}/01 One.mp3": {"title": "Uno"}}})

    assert {(tags.albumartist, tuple(tags.albumartists)) for tags in _copies(areas).values()} == {
        ("Various Artists", ("Various Artists",))
    }


def test_an_edited_artist_drops_the_tags_that_named_the_old_one(areas: Areas) -> None:
    build_inbox(
        areas.inbox / DATED,
        [
            InboxFile(
                f"0{track} Song {track}.mp3",
                "mp3",
                title=f"Song {track}",
                artist="Nina Simone",
                album="Dated",
                track=track,
                other={
                    "artists": ["Nina Simone"],
                    "artist_sort": "Simone, Nina",
                    "mb_artistid": ALICE_ID,
                    "mb_artistids": [ALICE_ID],
                    "albumartist": "Nina Simone",
                    "albumartist_sort": "Simone, Nina",
                    "mb_albumartistid": ALICE_ID,
                    "mb_albumartistids": [ALICE_ID],
                },
            )
            for track in (1, 2)
        ],
    )
    with areas.client() as client:
        _add_edited(
            client,
            DATED,
            {
                "album_tags": {"albumartist": "Alice"},
                "tracks": {f"{DATED}/01 Song 1.mp3": {"artist": "Nina S"}},
            },
        )

    copies = sorted(_copies(areas).values(), key=lambda tags: tags.track)
    assert [(tags.artist, tags.artists, tags.artist_sort, tags.mb_artistid) for tags in copies] == [
        ("Nina S", ["Nina S"], "", ""),
        ("Nina Simone", ["Nina Simone"], "Simone, Nina", ALICE_ID),
    ]
    assert {
        (tags.albumartist, tuple(tags.albumartists), tags.albumartist_sort, tags.mb_albumartistid)
        for tags in copies
    } == {("Alice", ("Alice",), "", "")}


def test_edits_that_change_only_a_later_file_still_count(areas: Areas) -> None:
    """The album's tags are shown from its first file, so undoing the year's
    edit on it shows no change, though the second file's year still changes.
    """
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
                year=year,
            )
            for track, year in ((1, 1994), (2, 1995))
        ],
    )
    with areas.client() as client:
        question = start_waiting(client, DATED).question
        for year in (1996, 1994):
            waiting = answer_settled(
                client,
                {
                    "action": "edit_own_tags",
                    "album": question.album,
                    "revision": question.revision,
                    "album_tags": {"year": year},
                },
            )
            assert waiting.status == "waiting", waiting
            question = waiting.question

        assert question.own_tags_edited
        assert not any(tag.changed for tag in question.own_tags.album_tags)
        done = answer_kept(
            client, {"action": "as_is", "album": question.album, "revision": question.revision}
        )
        assert done.status == "finished", done
        [album] = done.albums
        assert isinstance(album, ImportedAlbum), album
        assert album.tags == "own_edited"

    assert sorted(tags.year for tags in _copies(areas).values()) == [1994, 1994]


def test_an_album_artist_given_to_a_split_album_files_every_track_under_it(
    areas: Areas,
) -> None:
    """The files' album artists differ, so the alignment guessed a
    compilation; the edit settles it for both tracks.
    """
    _build_various_with_ids(areas, One="Alice", Two="Bob")
    with areas.client() as client:
        _add_edited(client, VARIOUS, {"album_tags": {"albumartist": "Alice"}})

    copies = _copies(areas)
    assert sorted(copies) == ["Alice/Mixed/01 One.mp3", "Alice/Mixed/02 Two.mp3"]
    assert {tags.comp for tags in copies.values()} == {False}


def test_a_compilation_edited_in_a_title_stays_one(areas: Areas) -> None:
    build_inbox(
        areas.inbox / VARIOUS,
        [
            InboxFile(
                f"0{track} {title}.mp3",
                "mp3",
                title=title,
                artist=artist,
                album="Mixed",
                track=track,
                other={"albumartist": "Various Artists", "comp": True},
            )
            for track, title, artist in ((1, "One", "Alice"), (2, "Two", "Bob"))
        ],
    )
    with areas.client() as client:
        _add_edited(client, VARIOUS, {"tracks": {f"{VARIOUS}/01 One.mp3": {"title": "Uno"}}})

    copies = _copies(areas)
    assert sorted(copies) == ["Compilations/Mixed/01 Uno.mp3", "Compilations/Mixed/02 Two.mp3"]
    assert {tags.comp for tags in copies.values()} == {True}


def test_the_largest_numbers_allowed_are_stored(areas: Areas) -> None:
    """In the demo album's FLAC and MP3 files."""
    with areas.client() as client:
        _add_edited(
            client,
            PASTEL_BLUES,
            {
                "album_tags": {"year": 9999},
                "tracks": {
                    f"{PASTEL_BLUES}/01 Be My Husband.flac": {"track": 65535, "disc": 65535},
                    f"{PASTEL_BLUES}/02 Nobody Knows You When You're Down and Out.mp3": {
                        "track": 65534,
                        "disc": 65535,
                    },
                },
            },
        )

    assert sorted((tags.year, tags.disc, tags.track) for tags in _copies(areas).values()) == [
        (9999, 65535, 65534),
        (9999, 65535, 65535),
    ]


@pytest.mark.parametrize(
    "edits",
    [
        pytest.param(None, id="no edit"),
        pytest.param(
            {"tracks": {f"{VARIOUS}/01 One.mp3": {"title": "One"}}}, id="edit that changes nothing"
        ),
    ],
)
def test_an_unedited_various_artists_album_is_added_as_it_is(
    areas: Areas, edits: Mapping[str, object] | None
) -> None:
    """Beets' alignment clears the flag of an album whose files all name the
    same album artist, even Various Artists; it is still not an edit.
    """
    build_inbox(
        areas.inbox / VARIOUS,
        [
            InboxFile(
                f"0{track} {title}.mp3",
                "mp3",
                title=title,
                artist=artist,
                album="Mixed",
                track=track,
                other={"albumartist": "Various Artists", "comp": True},
            )
            for track, title, artist in ((1, "One", "Alice"), (2, "Two", "Bob"))
        ],
    )
    inbox = files(areas.inbox / VARIOUS)
    with areas.client() as client:
        question = start_waiting(client, VARIOUS).question
        if edits is not None:
            waiting = answer_settled(
                client,
                {"action": "edit_own_tags", "album": question.album, "revision": question.revision}
                | dict(edits),
            )
            assert waiting.status == "waiting", waiting
            question = waiting.question

        assert not question.own_tags_edited
        done = answer_kept(
            client, {"action": "as_is", "album": question.album, "revision": question.revision}
        )
        assert done.status == "finished", done
        [album] = done.albums
        assert isinstance(album, ImportedAlbum), album
        assert album.tags == "own"

    # The copies are the inbox files, byte for byte.
    copies = [digest for digest in files(areas.music).values() if digest != "folder"]
    assert sorted(copies) == sorted(inbox.values())


UNNAMED = "Unnamed"
"""An album whose FLAC files have no album artist."""


@pytest.mark.parametrize(
    ("artist", "edits", "album_artist"),
    [
        pytest.param(
            "Nina Simon",
            {"artist": "Nina Simone"},
            ("Nina Simone", ("Nina Simone",)),
            id="misspelt artist corrected",
        ),
        pytest.param(
            "", {"artist": "Nina Simone"}, ("Nina Simone", ("Nina Simone",)), id="artist given"
        ),
        pytest.param("", {"title": "Renamed"}, ("", ()), id="no artist at all"),
    ],
)
def test_with_no_album_artist_it_follows_the_edited_track_artists(
    areas: Areas,
    artist: str,
    edits: Mapping[str, object],
    album_artist: tuple[str, tuple[str, ...]],
) -> None:
    paths = [f"0{track} Song {track}.flac" for track in (1, 2)]
    build_inbox(
        areas.inbox / UNNAMED,
        [
            InboxFile(
                path, "flac", title=f"Song {track}", artist=artist, album="Unnamed", track=track
            )
            for track, path in enumerate(paths, start=1)
        ],
    )
    with areas.client() as client:
        _add_edited(client, UNNAMED, {"tracks": {f"{UNNAMED}/{path}": edits for path in paths}})

    copies = _copies(areas)
    assert {(tags.albumartist, tuple(tags.albumartists)) for tags in copies.values()} == {
        album_artist
    }
    if album_artist[0]:
        assert {path.split("/")[0] for path in copies} == {album_artist[0]}
