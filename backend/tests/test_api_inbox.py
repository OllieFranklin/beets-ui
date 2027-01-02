"""GET /api/inbox: the inbox as albums, in import order, and its folders as a
tree. The listing and the import read through one reader, so they
find the same albums.
"""

from pathlib import PurePosixPath
lazy from pathlib import Path

import pytest
lazy from fastapi.testclient import TestClient

from beets_ui.library import inbox_listing, paths
from beets_ui.library.paths import relative_report
from beets_ui.models.inbox import Inbox, InboxAlbum, InboxFolder
from beets_ui.models.left_out import LeftOutFile
from tests.importing import Areas, files, import_as_is, make_areas
from tests.inbox_builder import InboxFile, build_inbox
from tests.seed import (
    AGAETIS_BYRJUN,
    ARKHON,
    COLOSSAL_YOUTH,
    CONATUS,
    DEDICATION,
    DUMMY,
    LOADED,
    MEZZANINE,
    OKOVI,
    PAINFUL,
    PASTEL_BLUES,
    SIMPLE_THINGS,
    STRIDULUM,
    TAIGA,
    ULTRA,
    VERSIONS,
    WHITE_ALBUM,
)

# Added to the demo inbox: a folder of two albums with a folder of scans, and
# an album whose discs are sibling folders, beside another album (alone, Beets
# would take their parent for the album's folder).
VARIOUS = "Various"
DISCS = "Boxed"
_EXTRA_FILES = [
    InboxFile(f"{VARIOUS}/One/01 A.mp3", "mp3", title="A", artist="One", album="One"),
    InboxFile(f"{VARIOUS}/Two/01 B.flac", "flac", title="B", artist="Two", album="Two"),
    InboxFile(f"{VARIOUS}/Scans/front.jpg", "not_audio"),
    InboxFile(f"{DISCS}/Bonus/01 E.mp3", "mp3", title="E", artist="S", album="Bonus"),
    InboxFile(f"{DISCS}/Set Disc 1/01 C.mp3", "mp3", title="C", artist="S", album="Set", disc=1),
    InboxFile(f"{DISCS}/Set Disc 2/01 D.mp3", "mp3", title="D", artist="S", album="Set", disc=2),
]


@pytest.fixture
def areas(tmp_path: Path) -> Areas:
    return make_areas(tmp_path)


@pytest.fixture
def extended(areas: Areas) -> Areas:
    build_inbox(areas.inbox, _EXTRA_FILES)
    return areas


def _inbox(client: TestClient) -> Inbox:
    response = client.get("/api/inbox")
    assert response.status_code == 200, response.text
    return Inbox.model_validate_json(response.content)


def _folders(folders: list[InboxFolder]) -> dict[str, InboxFolder]:
    """Every folder in the tree, by path."""
    found: dict[str, InboxFolder] = {}
    for folder in folders:
        found[folder.path] = folder
        found.update(_folders(folder.folders))
    return found


def test_the_seeded_inbox_is_listed_as_albums_in_import_order(areas: Areas) -> None:
    inbox_before = files(areas.inbox)

    inbox = _inbox(areas.client())

    assert inbox.albums == [
        InboxAlbum(
            folders=[MEZZANINE],
            disc_folders=[],
            track_count=2,
            formats=["FLAC", "MP3"],
            disc_count=1,
            left_out=[],
            name_usable=True,
            mixed_album_tags=False,
        ),
        InboxAlbum(
            folders=[PASTEL_BLUES],
            disc_folders=[],
            track_count=2,
            formats=["FLAC", "MP3"],
            disc_count=1,
            left_out=[LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
            name_usable=True,
            mixed_album_tags=False,
        ),
        InboxAlbum(
            folders=[DUMMY],
            disc_folders=[],
            track_count=1,
            formats=["FLAC"],
            disc_count=1,
            left_out=[
                LeftOutFile(path=f"{DUMMY}/02 Sour Times", reason="no_extension"),
                LeftOutFile(path=f"{DUMMY}/03 Strangers.wav", reason="mp3_in_wav"),
            ],
            name_usable=True,
            mixed_album_tags=False,
        ),
        InboxAlbum(
            folders=[AGAETIS_BYRJUN],
            disc_folders=[],
            track_count=2,
            formats=["FLAC", "MP3"],
            disc_count=1,
            left_out=[],
            name_usable=True,
            mixed_album_tags=False,
        ),
        # One album with two discs, not two albums.
        InboxAlbum(
            folders=[WHITE_ALBUM, f"{WHITE_ALBUM}/CD1", f"{WHITE_ALBUM}/CD2"],
            disc_folders=[f"{WHITE_ALBUM}/CD1", f"{WHITE_ALBUM}/CD2"],
            track_count=3,
            formats=["FLAC", "MP3"],
            disc_count=2,
            left_out=[],
            name_usable=True,
            mixed_album_tags=False,
        ),
        # Plain albums, alike.
        *(
            InboxAlbum(
                folders=[folder],
                disc_folders=[],
                track_count=2,
                formats=["FLAC", "MP3"],
                disc_count=1,
                left_out=[],
                name_usable=True,
                mixed_album_tags=False,
            )
            for folder in (
                LOADED,
                PAINFUL,
                COLOSSAL_YOUTH,
                SIMPLE_THINGS,
                ARKHON,
                CONATUS,
                OKOVI,
                STRIDULUM,
                TAIGA,
                VERSIONS,
                DEDICATION,
                ULTRA,
            )
        ),
    ]
    assert inbox.left_out == []
    assert inbox.folders == [
        InboxFolder(
            path=".",
            name="Inbox",
            album=None,
            folders=[
                InboxFolder(
                    path=MEZZANINE,
                    name=MEZZANINE,
                    album=0,
                    folders=[],
                ),
                InboxFolder(
                    path=PASTEL_BLUES,
                    name=PASTEL_BLUES,
                    album=1,
                    folders=[],
                ),
                InboxFolder(
                    path=DUMMY,
                    name=DUMMY,
                    album=2,
                    folders=[],
                ),
                InboxFolder(
                    path=AGAETIS_BYRJUN,
                    name=AGAETIS_BYRJUN,
                    album=3,
                    folders=[],
                ),
                InboxFolder(
                    path=WHITE_ALBUM,
                    name=WHITE_ALBUM,
                    album=4,
                    # Its discs' folders are part of the album, not folders of their own.
                    folders=[],
                ),
                *(
                    InboxFolder(
                        path=folder,
                        name=folder,
                        album=album,
                        folders=[],
                    )
                    for album, folder in enumerate(
                        (
                            LOADED,
                            PAINFUL,
                            COLOSSAL_YOUTH,
                            SIMPLE_THINGS,
                            ARKHON,
                            CONATUS,
                            OKOVI,
                            STRIDULUM,
                            TAIGA,
                            VERSIONS,
                            DEDICATION,
                            ULTRA,
                        ),
                        start=5,
                    )
                ),
            ],
        )
    ]
    assert files(areas.inbox) == inbox_before


def test_files_in_folders_with_no_audio_belong_to_no_album(extended: Areas) -> None:
    inbox = _inbox(extended.client())

    assert inbox.left_out == [LeftOutFile(path=f"{VARIOUS}/Scans/front.jpg", reason="not_audio")]
    scans = _folders(inbox.folders)[f"{VARIOUS}/Scans"]
    assert scans.album is None


@pytest.mark.parametrize(
    "folder",
    [f"{WHITE_ALBUM}/CD1", f"{WHITE_ALBUM}/CD2", f"{DISCS}/Set Disc 2"],
)
def test_the_folders_of_an_album_after_its_first_are_not_in_the_tree(
    extended: Areas, folder: str
) -> None:
    inbox = _inbox(extended.client())

    assert folder not in _folders(inbox.folders)


def test_the_sibling_discs_are_one_album_marked_at_its_first_disc(extended: Areas) -> None:
    inbox = _inbox(extended.client())

    first = _folders(inbox.folders)[f"{DISCS}/Set Disc 1"]

    assert first.album is not None
    assert inbox.albums[first.album].folders == [f"{DISCS}/Set Disc 1", f"{DISCS}/Set Disc 2"]
    assert inbox.albums[first.album].disc_count == 2


def _list(areas: Areas, name: str, layout: list[InboxFile]) -> Inbox:
    """The listing of a new inbox holding only ``layout``."""
    inbox = areas.inbox.parent / name
    build_inbox(inbox, layout)
    return _inbox(Areas(config=areas.config, music=areas.music, inbox=inbox).client())


def _disc(path: str, disc: int) -> InboxFile:
    return InboxFile(path, "mp3", title=path, artist="S", album="Set", disc=disc)


_SCANS = "front.jpg"


@pytest.mark.parametrize(
    ("layout", "discs"),
    [
        # Below the album's first folder, with a folder of scans in a disc.
        (
            [
                _disc("N/CD1/01.mp3", 1),
                InboxFile(f"N/CD1/Scans/{_SCANS}", "not_audio"),
                _disc("N/CD2/01.mp3", 2),
            ],
            ["N/CD1", "N/CD2"],
        ),
        # Beside each other, with scans in the first disc, then in the second.
        (
            [
                _disc("B/Set Disc 1/01.mp3", 1),
                InboxFile(f"B/Set Disc 1/Scans/{_SCANS}", "not_audio"),
                _disc("B/Set Disc 2/01.mp3", 2),
                _disc("B/Bonus/01.mp3", 1),
            ],
            ["B/Set Disc 1", "B/Set Disc 2"],
        ),
        (
            [
                _disc("B/Set Disc 1/01.mp3", 1),
                _disc("B/Set Disc 2/01.mp3", 2),
                InboxFile(f"B/Set Disc 2/Scans/{_SCANS}", "not_audio"),
                _disc("B/Bonus/01.mp3", 1),
            ],
            ["B/Set Disc 1", "B/Set Disc 2"],
        ),
    ],
)
def test_an_album_names_its_disc_folders_and_not_the_folders_inside_a_disc(
    areas: Areas, layout: list[InboxFile], discs: list[str]
) -> None:
    inbox = _list(areas, "discs", layout)

    [album] = [album for album in inbox.albums if len(album.folders) > 1]
    assert album.disc_folders == discs


def test_an_album_whose_discs_are_not_folders_names_none(areas: Areas) -> None:
    inbox = _list(areas, "plain", [_disc("A/01.mp3", 1), _disc("A/02.mp3", 2)])

    assert [album.disc_folders for album in inbox.albums] == [[]]


def test_an_album_that_cannot_be_found_by_its_reported_name_says_so(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A name that is not valid UTF-8 is reported with its bytes escaped, and
    # the import can't find the folder by that. Windows can't make such a
    # name, so the report is changed as escaping would change it.
    def escaped(path: bytes, root: Path) -> str:
        return relative_report(path, root).replace(PASTEL_BLUES, f"{PASTEL_BLUES}\\xe9")

    monkeypatch.setattr(inbox_listing, "relative_report", escaped)
    monkeypatch.setattr(paths, "relative_report", escaped)

    inbox = _inbox(areas.client())

    assert [album.folders for album in inbox.albums if not album.name_usable] == [
        [f"{PASTEL_BLUES}\\xe9"]
    ]


def _tagged(name: str, album: str) -> InboxFile:
    return InboxFile(f"Loose/{name}.mp3", "mp3", title=name, artist="L", album=album)


@pytest.mark.parametrize(
    ("layout", "mixed"),
    [
        ([_tagged("01", "One"), _tagged("02", "Two")], True),
        ([_tagged("01", "One"), _tagged("02", "")], True),
        ([_tagged("01", "One"), _tagged("02", "One")], False),
        # A file that is not imported has no say.
        ([_tagged("01", "One"), InboxFile("Loose/cover.jpg", "not_audio")], False),
    ],
)
def test_an_album_says_whether_its_files_disagree_on_their_album_tag(
    areas: Areas, layout: list[InboxFile], *, mixed: bool
) -> None:
    inbox = _list(areas, "mixed", layout)

    assert [album.mixed_album_tags for album in inbox.albums] == [mixed]


def test_an_album_of_tracks_loose_in_the_inbox_is_marked_at_the_inbox(areas: Areas) -> None:
    empty = areas.inbox.parent / "loose"
    build_inbox(empty, [InboxFile("01 A.mp3", "mp3", title="A", artist="L", album="Loose")])

    inbox = _inbox(Areas(config=areas.config, music=areas.music, inbox=empty).client())

    [root] = inbox.folders
    assert (root.path, root.album, root.folders) == (".", 0, [])
    assert inbox.albums[0].folders == ["."]


def test_sibling_discs_at_the_top_of_the_inbox_are_one_album(
    areas: Areas,
) -> None:
    # Beside another album: alone, Beets would take the inbox for the album's folder.
    empty = areas.inbox.parent / "discs"
    build_inbox(
        empty,
        [
            InboxFile("Bonus/01 E.mp3", "mp3", title="E", artist="S", album="Bonus"),
            InboxFile("Set Disc 1/01 C.mp3", "mp3", title="C", artist="S", album="Set", disc=1),
            InboxFile("Set Disc 2/01 D.mp3", "mp3", title="D", artist="S", album="Set", disc=2),
        ],
    )

    inbox = _inbox(Areas(config=areas.config, music=areas.music, inbox=empty).client())

    [root] = inbox.folders
    [_, first] = root.folders
    assert first.album is not None
    assert first.path == "Set Disc 1"
    assert inbox.albums[first.album].folders == ["Set Disc 1", "Set Disc 2"]


@pytest.mark.parametrize("folder", [".", VARIOUS, WHITE_ALBUM, DISCS, DUMMY])
def test_importing_a_folders_albums_finds_them_as_the_listing_gives_them(
    extended: Areas, folder: str
) -> None:
    inbox = _inbox(extended.client())
    listed = [
        album
        for album in inbox.albums
        if folder == "." or PurePosixPath(album.folders[0]).is_relative_to(folder)
    ]

    status = import_as_is(extended.client(), folder)

    assert status.status == "finished"
    assert [(album.folders, album.left_out) for album in status.albums] == [
        (album.folders, album.left_out) for album in listed
    ]
    assert [album.track_count for album in status.albums if album.result == "imported"] == [
        album.track_count for album in listed
    ]
    if folder == ".":
        assert status.left_out == inbox.left_out
