"""Editing tags in the review, saved when the album is kept: in the library,
in its files, and where its files and art are. Saves that fail are in
test_api_import_review_edit_failures.py, and refused edits in
test_api_import_review_edit_refusals.py. Each test runs the app's lifespan
(``with client``), as in test_api_import_answers.py.
"""

import os
import sqlite3
from contextlib import closing
lazy from pathlib import Path

import pytest
from pydantic import TypeAdapter

from beets_ui.models.import_results import ImportedAlbum
from beets_ui.models.imports import ImportRunning
from beets_ui.models.left_out import LeftOutFile
from beets_ui.models.review import EditableTag
from tests.importing import (
    LIBRARY_AS_READ,
    PASTEL_BLUES_AS_READ,
    PASTEL_BLUES_COPIES,
    Areas,
    add_as_is_for_review,
    albums_folder,
    answer,
    answer_settled,
    files,
    music_files,
    reviewing,
    row_paths,
    settle,
    start_waiting,
    status_of,
    track_rows,
    tracks,
)
from tests.inbox_builder import InboxFile, build_inbox, read_tag, write_tags
from tests.seed import AGAETIS_BYRJUN, PASTEL_BLUES

FIRST, SECOND = PASTEL_BLUES_COPIES


def _paths(areas: Areas) -> list[str]:
    return [path.relative_to(areas.music).as_posix() for path in music_files(areas)]


def _give_art(areas: Areas, folder: Path) -> bytes:
    """Give the one imported album art in ``folder``, as no plugin fetches any
    yet. Returns the image.
    """
    cover = folder / "cover.jpg"
    _ = cover.write_bytes(b"an image")
    with closing(sqlite3.connect(areas.library)) as conn, conn:
        _ = conn.execute("UPDATE albums SET artpath = ?", (os.fsencode(cover),))
    return b"an image"


def _art_row(areas: Areas) -> str:
    with closing(sqlite3.connect(areas.library)) as conn:
        rows = conn.execute("SELECT artpath FROM albums").fetchall()
    [(path,)] = TypeAdapter(list[tuple[bytes]]).validate_python(rows)
    return os.fsdecode(path)


def test_an_album_tag_and_a_track_tag_edited_are_kept_in_the_library_and_the_files(
    areas: Areas,
) -> None:
    inbox = files(areas.inbox)
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        untouched = (areas.music / SECOND).stat().st_size

        accepted = answer(
            client,
            {
                "action": "keep",
                "album": review.album,
                "album_tags": {"label": " Philips "},
                "tracks": {FIRST: {"comments": "The opener"}},
            },
        )
        status = settle(client)

        assert accepted.status_code == 202, accepted.text
        # While it saves, the import runs and reports the review as it was.
        assert status_of(accepted) == ImportRunning(
            status="running",
            chosen=[PASTEL_BLUES],
            albums=[],
            left_out=[],
            looking_up=None,
            editing=None,
            saving=review,
        )
        assert status.status == "finished"
        assert status.albums == [
            ImportedAlbum(
                result="imported",
                folders=[PASTEL_BLUES],
                tags="own",
                edited=True,
                album_id=1,
                track_count=2,
                left_out=[LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
                duplicates=None,
            )
        ]
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
    assert untouched > 0
    assert track_rows(areas, "label", "comments") == [("Philips", "The opener"), ("Philips", "")]
    assert [read_tag(areas.music / copy, "label") for copy in (FIRST, SECOND)] == ["Philips"] * 2
    assert read_tag(areas.music / FIRST, "comments") == "The opener"
    assert not read_tag(areas.music / SECOND, "comments")
    # Nothing moved, and nothing else is left in the music folder.
    assert _paths(areas) == sorted(PASTEL_BLUES_COPIES)
    assert files(areas.inbox) == inbox


def test_a_track_not_edited_is_not_written(areas: Areas) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        before = (areas.music / SECOND).read_bytes()

        _ = answer_settled(
            client,
            {"action": "keep", "album": review.album, "tracks": {FIRST: {"bpm": 90}}},
        )

    assert (areas.music / SECOND).read_bytes() == before
    assert read_tag(areas.music / FIRST, "bpm") == 90


def test_a_tag_is_cleared_one_with_no_value_is_added_and_one_the_tracks_disagreed_on_is_set(
    areas: Areas,
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, AGAETIS_BYRJUN).review
        # Only its first track has a year, so each lists its own.
        assert "year" not in {tag.tag for tag in review.tags}
        first, second = (track.path for track in review.tracks)

        _ = answer_settled(
            client,
            {
                "action": "keep",
                "album": review.album,
                "album_tags": {
                    "year": 2000,
                    "genres": ["Post-rock", "", " Ambient "],
                    "comp": True,
                },
                "tracks": {first: {"track": None}, second: {"rg_track_gain": -7.123}},
            },
        )

    assert track_rows(areas, "year", "comp", "track") == [(2000, 1, 0), (2000, 1, 2)]
    for path, track in zip(row_paths(areas), (0, 2), strict=True):
        file = areas.music / path
        assert read_tag(file, "year") == 2000
        assert read_tag(file, "genres") == ["Post-rock", "Ambient"]
        assert read_tag(file, "comp") is True
        assert (read_tag(file, "track") or 0) == track
    # The file holds two decimals, and the library what the file holds.
    gain = read_tag(areas.music / row_paths(areas)[1], "rg_track_gain")
    assert gain == -7.12
    assert track_rows(areas, "rg_track_gain") == [(None,), (gain,)]


def test_an_album_title_and_a_track_title_edited_move_the_files_and_the_art(
    areas: Areas,
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        image = _give_art(areas, areas.music / "Nina Simone" / "Pastel Blues")

        status = answer_settled(
            client,
            {
                "action": "keep",
                "album": review.album,
                "album_tags": {"album": "Pastel Blues (1965)", "albumartist": "Dr. Nina Simone"},
                "tracks": {FIRST: {"title": "My Husband"}},
            },
        )

        assert status.status == "finished"
        assert tracks(client) == [
            *LIBRARY_AS_READ,
            ("My Husband", "Nina Simone", "Pastel Blues (1965)"),
            (PASTEL_BLUES_AS_READ[1][0], "Nina Simone", "Pastel Blues (1965)"),
        ]
    folder = "Dr. Nina Simone/Pastel Blues (1965)"
    assert row_paths(areas) == [
        f"{folder}/01 My Husband.flac",
        f"{folder}/02 Nobody Knows You When You're Down and Out.mp3",
    ]
    assert _paths(areas) == sorted([*row_paths(areas), f"{folder}/cover.jpg"])
    assert (areas.music / folder / "cover.jpg").read_bytes() == image
    assert _art_row(areas).endswith("cover.jpg")
    assert "(1965)" in _art_row(areas)
    # The old folders are gone.
    assert [path.name for path in areas.music.iterdir()] == ["Dr. Nina Simone"]


def _build_named(areas: Areas) -> str:
    """An album whose tracks name their artist in every form."""
    build_inbox(
        areas.inbox / "Named",
        [
            InboxFile(
                f"0{number} {title}.flac",
                "flac",
                title=title,
                artist="Nina Simone",
                album="Named",
                track=number,
                other={
                    "artists": ["Nina Simone"],
                    "artist_sort": "Simone, Nina",
                    "mb_artistid": "an-artist",
                    "mb_artistids": ["an-artist"],
                    "albumartist": "Nina Simone",
                    "albumartists": ["Nina Simone"],
                },
            )
            for number, title in enumerate(("One", "Two"), start=1)
        ],
    )
    return "Named"


@pytest.mark.parametrize(
    ("edited", "artists"),
    [
        ({"artist": "Nina"}, ["Nina"]),
        ({"artist": "Nina", "artists": ["Nina", "Al Schackman"]}, ["Nina", "Al Schackman"]),
    ],
)
def test_editing_an_artist_sets_its_multi_valued_tag_unless_that_is_edited_and_nothing_else(
    areas: Areas, edited: dict[str, object], artists: list[str]
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, _build_named(areas)).review
        path = review.tracks[0].path

        _ = answer_settled(
            client,
            {
                "action": "keep",
                "album": review.album,
                "album_tags": {"albumartist": "Eunice Waymon"},
                "tracks": {path: edited},
            },
        )

    first, second = (areas.music / path for path in row_paths(areas))
    assert read_tag(first, "artist") == "Nina"
    assert read_tag(first, "artists") == artists
    assert read_tag(first, "artist_sort") == "Simone, Nina"
    assert read_tag(first, "mb_artistid") == "an-artist"
    assert read_tag(second, "artists") == ["Nina Simone"]
    for file in (first, second):
        assert read_tag(file, "albumartist") == "Eunice Waymon"
        assert read_tag(file, "albumartists") == ["Eunice Waymon"]
    assert track_rows(areas, "artist_sort", "mb_artistid") == [("Simone, Nina", "an-artist")] * 2


@pytest.mark.parametrize(
    ("edited", "one", "many"),
    [
        ({"albumtype": "single"}, "single", ["single", "remix"]),
        ({"albumtype": "remix"}, "remix", ["remix"]),
        ({"albumtype": None}, None, []),
        ({"albumtypes": ["album", "live"]}, "album", ["album", "live"]),
        ({"albumtype": "live", "albumtypes": ["album", "live"]}, "live", ["live", "album"]),
    ],
)
def test_two_tags_a_file_keeps_in_one_place_are_edited_together(
    areas: Areas, edited: dict[str, object], one: str | None, many: list[str]
) -> None:
    """An edit to one would otherwise be undone by the other's old value."""
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        for copy in (FIRST, SECOND):
            write_tags(areas.music / copy, {"albumtype": "ep", "albumtypes": ["ep", "remix"]})
        with closing(sqlite3.connect(areas.library)) as conn, conn:
            stored = ("ep", "ep; remix")
            _ = conn.execute("UPDATE items SET albumtype = ?, albumtypes = ? WHERE id > 1", stored)
            _ = conn.execute("UPDATE albums SET albumtype = ?, albumtypes = ?", stored)

        _ = answer_settled(client, {"action": "keep", "album": review.album, "album_tags": edited})

    for copy in (FIRST, SECOND):
        assert (read_tag(areas.music / copy, "albumtype") or None) == one
        assert read_tag(areas.music / copy, "albumtypes") == many
    assert track_rows(areas, "albumtype", "albumtypes") == [(one or "", "; ".join(many))] * 2


def test_a_new_first_value_keeps_the_others_each_track_has(areas: Areas) -> None:
    _ = build_inbox(
        areas.inbox,
        [
            InboxFile(
                f"Typed/0{number}.flac",
                "flac",
                title=f"Song {number}",
                artist="Nina Simone",
                album="Typed",
                track=number,
                other={
                    "albumartist": "Nina Simone",
                    "albumtypes": ["album", other],
                    "mb_artistids": ["an-artist", "a-guest"],
                },
            )
            for number, other in ((1, "live"), (2, "remix"))
        ],
    )
    with areas.client() as client:
        review = add_as_is_for_review(client, "Typed").review
        path = review.tracks[0].path

        _ = answer_settled(
            client,
            {
                "action": "keep",
                "album": review.album,
                "album_tags": {"albumtype": "ep"},
                "tracks": {path: {"mb_artistid": "another"}},
            },
        )

    first, second = (areas.music / path for path in row_paths(areas))
    assert read_tag(first, "albumtypes") == ["ep", "live"]
    assert read_tag(second, "albumtypes") == ["ep", "remix"]
    assert read_tag(first, "mb_artistids") == ["another", "a-guest"]
    assert read_tag(second, "mb_artistids") == ["an-artist", "a-guest"]
    assert track_rows(areas, "albumtype", "albumtypes") == [
        ("ep", "ep; live"),
        ("ep", "ep; remix"),
    ]


def test_clearing_a_tag_clears_every_name_a_file_has_it_under(areas: Areas) -> None:
    original = areas.inbox / PASTEL_BLUES / "01 Be My Husband.flac"
    write_tags(original, {"barcode": "123"})
    # Another name Beets reads a barcode from, but never writes. It is as
    # long, so the file stays valid.
    tagged = original.read_bytes()
    assert tagged.count(b"BARCODE=123") == 1
    _ = original.write_bytes(tagged.replace(b"BARCODE=123", b"EAN/UPN=123"))
    assert read_tag(original, "barcode") == "123"
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review

        status = answer_settled(
            client, {"action": "keep", "album": review.album, "album_tags": {"barcode": None}}
        )

    assert status.status == "finished", status
    assert read_tag(areas.music / FIRST, "barcode") == ""
    assert track_rows(areas, "barcode") == [("",), ("",)]


def test_a_gain_or_peak_of_0_is_a_value_and_can_be_cleared(areas: Areas) -> None:
    album_tags = ("rg_album_gain", "rg_album_peak", "r128_album_gain")
    track_tags = ("rg_track_gain", "rg_track_peak", "r128_track_gain")
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review

        status = answer_settled(
            client,
            {
                "action": "keep",
                "album": review.album,
                "album_tags": dict.fromkeys(album_tags, 0),
                "tracks": {
                    FIRST: dict.fromkeys(track_tags, 0),
                    SECOND: dict.fromkeys(track_tags),
                },
            },
        )

    assert status.status == "finished", status
    for path in PASTEL_BLUES_COPIES:
        assert [read_tag(areas.music / path, tag) for tag in album_tags] == [0, 0, 0]
    assert [read_tag(areas.music / FIRST, tag) for tag in track_tags] == [0, 0, 0]
    assert track_rows(areas, *album_tags) == [(0, 0, 0)] * 2
    assert track_rows(areas, *track_tags) == [(0, 0, 0), (None, None, None)]


def test_an_album_added_with_a_release_is_edited_and_the_next_album_is_then_asked_about(
    areas: Areas,
) -> None:
    two = albums_folder(areas, "Two", [PASTEL_BLUES, AGAETIS_BYRJUN])
    with areas.client() as client:
        waiting = start_waiting(client, two)
        review = reviewing(
            client,
            {"action": "apply", "album": waiting.question.album, "revision": 1, "candidate": 0},
        ).review

        status = answer_settled(
            client,
            {"action": "keep", "album": review.album, "album_tags": {"label": "Verve"}},
        )

        assert status.status == "waiting"
        assert status.question.folders == [f"{two}/{AGAETIS_BYRJUN}"]
        [kept] = status.albums
        assert isinstance(kept, ImportedAlbum)
        assert (kept.tags, kept.edited) == ("candidate", True)
    assert track_rows(areas, "label", "mb_albumid") == [("Verve", "fake-pastel-blues")] * 2


def test_the_review_lists_every_tag_that_can_be_edited_with_or_without_a_value(
    areas: Areas,
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review

    editable = {tag.tag: tag for tag in review.editable}
    assert list(editable) == sorted(editable)
    # A missing one can be added.
    assert "genres" not in {tag.tag for tag in review.tags}
    assert [editable[tag] for tag in ("album", "comp", "genres", "rg_track_gain", "year")] == [
        EditableTag(
            tag="album", level="album", kind="text", required=True, minimum=None, maximum=None
        ),
        EditableTag(
            tag="comp", level="album", kind="yes_no", required=False, minimum=None, maximum=None
        ),
        EditableTag(
            tag="genres", level="album", kind="list", required=False, minimum=None, maximum=None
        ),
        EditableTag(
            tag="rg_track_gain",
            level="track",
            kind="decimal",
            required=False,
            minimum=-128,
            maximum=127,
        ),
        EditableTag(
            tag="year", level="album", kind="whole_number", required=False, minimum=1, maximum=9999
        ),
    ]
    assert editable["title"].level == "track"
    assert {"mb_albumid", "lyrics"}.isdisjoint(editable)


@pytest.mark.parametrize("nothing", [{}, {"album_tags": {}, "tracks": {}}, {"tracks": {FIRST: {}}}])
def test_keeping_with_no_edits_writes_nothing(areas: Areas, nothing: dict[str, object]) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        music = files(areas.music)

        accepted = answer(client, {"action": "keep", "album": review.album, **nothing})
        status = settle(client)

        running = status_of(accepted)
        assert isinstance(running, ImportRunning)
        assert running.saving is None
        assert status.status == "finished"
        [kept] = status.albums
        assert isinstance(kept, ImportedAlbum)
        assert not kept.edited
    assert files(areas.music) == music
