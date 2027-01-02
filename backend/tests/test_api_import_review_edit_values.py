"""What an edit in the review stores, in the library and in the files: tags
kept in two forms or under several names, zeros, and rounded numbers. Other
edits are in test_api_import_review_edits.py.
"""

import sqlite3
from contextlib import closing

import pytest

from tests.importing import (
    PASTEL_BLUES_COPIES,
    Areas,
    add_as_is_for_review,
    answer_settled,
    row_paths,
    track_rows,
)
from tests.inbox_builder import InboxFile, build_inbox, read_tag, write_tags
from tests.seed import PASTEL_BLUES

FIRST, SECOND = PASTEL_BLUES_COPIES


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


def test_the_albums_row_holds_a_number_as_its_files_do(areas: Areas) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review

        _ = answer_settled(
            client,
            {
                "action": "keep",
                "album": review.album,
                "album_tags": {"rg_album_gain": -7.123, "label": "Philips"},
            },
        )

    for path in PASTEL_BLUES_COPIES:
        assert read_tag(areas.music / path, "rg_album_gain") == -7.12
    assert track_rows(areas, "rg_album_gain") == [(-7.12,)] * 2
    with closing(sqlite3.connect(areas.library)) as conn:
        albums = conn.execute("SELECT rg_album_gain, label FROM albums").fetchall()
    assert albums == [(-7.12, "Philips")]
