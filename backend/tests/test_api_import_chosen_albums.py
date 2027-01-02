"""POST /api/import: importing several albums in one import, chosen one by
one, and leaving every other album alone, even in the same folder. Refused
choices are in test_api_import_refusals.py.
"""

import shutil
lazy from collections.abc import Sequence
lazy from pathlib import Path

import pytest
lazy from fastapi.testclient import TestClient

from beets_ui.library.chosen_albums import choose_albums
from beets_ui.library.paths import relative_report
from beets_ui.models.left_out import LeftOutFile
from tests.importing import (
    Areas,
    answer_kept,
    files,
    settle,
    tracks,
)
from tests.inbox_builder import InboxFile, build_inbox
lazy from beets_ui.models.imports import ImportStatus


def _track(path: str, album: str) -> InboxFile:
    title = f"{album} {path.split('/')[-1]}"
    return InboxFile(f"{path}.mp3", "mp3", title=title, artist="Various", album=album)


# Folders named so that Beets' order is theirs.
_LAYOUT = [
    _track("A/One/01", "One"),
    _track("A/Two/01", "Two"),
    InboxFile("A/Two/cover.jpg", "not_audio"),
    _track("A/Two/Bonus/01", "Two Bonus"),
    InboxFile("A/Scans/front.jpg", "not_audio"),
    _track("A/Zed/01", "Zed"),
    _track("B/Bonus/01", "Bonus"),
    _track("B/Set Disc 1/01", "Set"),
    _track("B/Set Disc 2/02", "Set"),
    _track("C/Deep/Only/01", "Only"),
    # Tracks loose in a folder, with an album in a folder below.
    _track("D/01", "Loose"),
    _track("D/Inner/01", "Inner"),
]


@pytest.fixture
def chosen_areas(areas: Areas, tmp_path: Path) -> Areas:
    """The areas, with an inbox of several albums in each of several folders."""
    inbox = tmp_path / "several"
    build_inbox(inbox, _LAYOUT)
    return Areas(config=areas.config, music=areas.music, inbox=inbox)


def _import(client: TestClient, albums: Sequence[str]) -> tuple[list[list[str]], ImportStatus]:
    """Import ``albums``, adding each with its own tags. Returns the folders
    asked about, in order, and how the import ended.
    """
    response = client.post("/api/import", json={"albums": albums})
    assert response.status_code == 202, response.text
    asked: list[list[str]] = []
    status = settle(client)
    while status.status == "waiting":
        asked.append(status.question.folders)
        status = answer_kept(
            client, {"action": "as_is", "album": status.question.album, "revision": 1}
        )
    return asked, status


def _imported(client: TestClient) -> set[str]:
    """The titles of the albums an import added."""
    return {album for _, artist, album in tracks(client) if artist == "Various"}


def test_only_the_chosen_albums_in_a_folder_are_asked_about_and_imported_in_listing_order(
    chosen_areas: Areas,
) -> None:
    inbox_before = files(chosen_areas.inbox)
    client = chosen_areas.client()

    asked, status = _import(client, ["A/Zed", "A/One"])

    assert asked == [["A/One"], ["A/Zed"]]
    assert status.status == "finished"
    assert status.chosen == ["A/One", "A/Zed"]
    assert [(album.folders, album.result) for album in status.albums] == [
        (["A/One"], "imported"),
        (["A/Zed"], "imported"),
    ]
    # Nothing is said about the cover beside the album not chosen.
    assert status.left_out == []
    assert _imported(client) == {"One", "Zed"}
    assert files(chosen_areas.inbox) == inbox_before


def test_sibling_discs_are_one_album_without_the_album_beside_them(chosen_areas: Areas) -> None:
    client = chosen_areas.client()

    asked, status = _import(client, ["B/Set Disc 1"])

    assert asked == [["B/Set Disc 1", "B/Set Disc 2"]]
    assert status.status == "finished"
    assert [album.track_count for album in status.albums if album.result == "imported"] == [2]
    assert _imported(client) == {"Set"}


def test_sibling_discs_at_the_top_of_the_inbox_can_be_imported(areas: Areas) -> None:
    build_inbox(areas.inbox, [_track("Set Disc 1/01", "Set"), _track("Set Disc 2/02", "Set")])
    client = areas.client()

    asked, _ = _import(client, ["Set Disc 1"])

    assert asked == [["Set Disc 1", "Set Disc 2"]]
    assert _imported(client) == {"Set"}


def test_tracks_loose_in_the_inbox_can_be_imported_without_the_albums_below(areas: Areas) -> None:
    build_inbox(areas.inbox, [_track("01", "Loose")])
    client = areas.client()

    asked, _ = _import(client, ["."])

    assert asked == [["."]]
    assert _imported(client) == {"Loose"}


def test_albums_in_different_top_folders_are_imported_in_one_import(chosen_areas: Areas) -> None:
    client = chosen_areas.client()

    asked, status = _import(client, ["C/Deep/Only", "B/Set Disc 1", "A/One"])

    assert asked == [["A/One"], ["B/Set Disc 1", "B/Set Disc 2"], ["C/Deep/Only"]]
    assert status.status == "finished"
    assert _imported(client) == {"One", "Set", "Only"}


@pytest.mark.parametrize("change", ["regrouped", "removed"])
def test_a_chosen_album_the_inbox_no_longer_has_when_its_turn_comes_is_reported(
    areas: Areas, tmp_path: Path, change: str
) -> None:
    inbox = tmp_path / "changing"
    build_inbox(
        inbox, [_track("AA/01", "AA"), _track("BB/CD1/01", "BB"), _track("BB/CD2/02", "BB")]
    )
    client = Areas(config=areas.config, music=areas.music, inbox=inbox).client()
    response = client.post("/api/import", json={"albums": ["AA", "BB"]})
    assert response.status_code == 202, response.text
    first = settle(client)
    assert first.status == "waiting"
    if change == "regrouped":
        # With a file beside them, Beets takes the discs for albums of their own.
        build_inbox(inbox, [InboxFile("BB/cover.jpg", "not_audio")])
    else:
        shutil.rmtree(inbox / "BB")

    status = answer_kept(client, {"action": "as_is", "album": first.question.album, "revision": 1})

    assert status.status == "finished"
    assert [(album.folders, album.result) for album in status.albums] == [
        (["AA"], "imported"),
        (["BB"], "not_found"),
    ]
    assert _imported(client) == {"AA"}


def test_files_in_no_album_are_reported_when_every_album_beside_them_is_chosen(
    chosen_areas: Areas,
) -> None:
    _, status = _import(chosen_areas.client(), ["A/One", "A/Two", "A/Two/Bonus", "A/Zed"])

    assert status.status == "finished"
    assert status.left_out == [LeftOutFile(path="A/Scans/front.jpg", reason="not_audio")]


@pytest.mark.parametrize(
    ("albums", "folders"),
    [
        (["A/One"], ["A/One"]),
        # Every album in A, whose folder of scans is none.
        (["A/One", "A/Two", "A/Two/Bonus", "A/Zed"], ["A"]),
        # Two's folder holds an album not chosen.
        (["A/Two", "A/Zed"], ["A/Two", "A/Zed"]),
        (["A/Two", "A/Two/Bonus"], ["A/Two"]),
        # Both discs are only in the folder above.
        (["B/Set Disc 1"], ["B"]),
        # That folder already holds the album beside the discs.
        (["B/Bonus", "B/Set Disc 1"], ["B"]),
        (["C/Deep/Only"], ["C"]),
        # An album in a folder that is handed over for the tracks loose in it.
        (["D", "D/Inner"], ["D"]),
        (["D"], ["D"]),
        (["D/Inner"], ["D/Inner"]),
        # Every album there is.
        (
            [
                "A/One",
                "A/Two",
                "A/Two/Bonus",
                "A/Zed",
                "B/Bonus",
                "B/Set Disc 1",
                "C/Deep/Only",
                "D",
                "D/Inner",
            ],
            ["."],
        ),
    ],
)
def test_beets_is_handed_the_highest_folders_whose_albums_are_all_chosen(
    chosen_areas: Areas, albums: list[str], folders: list[str]
) -> None:
    inbox = chosen_areas.inbox.resolve()

    chosen = choose_albums(chosen_areas.inbox, albums)

    assert [relative_report(folder, inbox) for folder in chosen.folders] == folders
