"""GET /api/inbox: the inbox as albums, in import order, and which folders
can be imported. The listing and the import read through one reader, so they
find the same albums.
"""

lazy from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from beets_ui.app import create_app
from beets_ui.library import list_inbox
from beets_ui.library.inbox_listing import importable_albums
from beets_ui.locations import Locations
from beets_ui.models.imports import LeftOutFile
from beets_ui.models.inbox import Inbox, InboxAlbum, InboxFolder
from tests.importing import Areas, files, import_as_is, make_areas
from tests.inbox_builder import InboxFile, build_inbox
from tests.seed import AGAETIS_BYRJUN, DUMMY, PASTEL_BLUES, WHITE_ALBUM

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
            folders=[PASTEL_BLUES],
            track_count=2,
            formats=["FLAC", "MP3"],
            disc_count=1,
            left_out=[LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")],
        ),
        InboxAlbum(
            folders=[DUMMY],
            track_count=1,
            formats=["FLAC"],
            disc_count=1,
            left_out=[
                LeftOutFile(path=f"{DUMMY}/02 Sour Times", reason="no_extension"),
                LeftOutFile(path=f"{DUMMY}/03 Strangers.wav", reason="mp3_in_wav"),
            ],
        ),
        InboxAlbum(
            folders=[AGAETIS_BYRJUN],
            track_count=2,
            formats=["FLAC", "MP3"],
            disc_count=1,
            left_out=[],
        ),
        # One album with two discs, not two albums.
        InboxAlbum(
            folders=[WHITE_ALBUM, f"{WHITE_ALBUM}/CD1", f"{WHITE_ALBUM}/CD2"],
            track_count=3,
            formats=["FLAC", "MP3"],
            disc_count=2,
            left_out=[],
        ),
    ]
    assert inbox.left_out == []
    assert inbox.folders == [
        InboxFolder(
            path=".",
            name="Inbox",
            # Importing the whole inbox is a later story.
            importable=False,
            album=None,
            albums=[],
            folders=[
                InboxFolder(
                    path=PASTEL_BLUES,
                    name=PASTEL_BLUES,
                    importable=True,
                    album=0,
                    albums=[0],
                    folders=[],
                ),
                InboxFolder(
                    path=DUMMY, name=DUMMY, importable=True, album=1, albums=[1], folders=[]
                ),
                InboxFolder(
                    path=AGAETIS_BYRJUN,
                    name=AGAETIS_BYRJUN,
                    importable=True,
                    album=2,
                    albums=[2],
                    folders=[],
                ),
                InboxFolder(
                    path=WHITE_ALBUM,
                    name=WHITE_ALBUM,
                    importable=True,
                    album=3,
                    albums=[3],
                    # Its discs' folders are part of the album, not folders of their own.
                    folders=[],
                ),
            ],
        )
    ]
    assert files(areas.inbox) == inbox_before


def test_files_in_folders_with_no_audio_belong_to_no_album(extended: Areas) -> None:
    inbox = _inbox(extended.client())

    assert inbox.left_out == [LeftOutFile(path=f"{VARIOUS}/Scans/front.jpg", reason="not_audio")]
    scans = _folders(inbox.folders)[f"{VARIOUS}/Scans"]
    assert (scans.importable, scans.album, scans.albums) == (False, None, [])


@pytest.mark.parametrize(
    ("folder", "albums"),
    [
        (PASTEL_BLUES, [PASTEL_BLUES]),
        # A parent of several albums imports each of them.
        (VARIOUS, [f"{VARIOUS}/One", f"{VARIOUS}/Two"]),
        (f"{VARIOUS}/One", [f"{VARIOUS}/One"]),
        # A multi-disc album's parent, whether its discs are below it or beside each other.
        (WHITE_ALBUM, [WHITE_ALBUM]),
        (DISCS, [f"{DISCS}/Bonus", f"{DISCS}/Set Disc 1"]),
    ],
)
def test_a_folder_that_splits_no_album_can_be_imported(
    extended: Areas, folder: str, albums: list[str]
) -> None:
    inbox = _inbox(extended.client())

    chosen = _folders(inbox.folders)[folder]

    assert chosen.importable
    assert [inbox.albums[position].folders[0] for position in chosen.albums] == albums


@pytest.mark.parametrize(
    "folder",
    [
        # Imported alone, a disc would be half an album.
        f"{WHITE_ALBUM}/CD1",
        f"{WHITE_ALBUM}/CD2",
        f"{DISCS}/Set Disc 1",
        f"{DISCS}/Set Disc 2",
        # No album at all.
        f"{VARIOUS}/Scans",
    ],
)
def test_a_folder_that_would_split_an_album_or_holds_none_cannot_be_imported(
    extended: Areas, folder: str
) -> None:
    inbox = _inbox(extended.client())

    assert importable_albums(folder, inbox.albums) is None


@pytest.mark.parametrize(
    "folder",
    [f"{WHITE_ALBUM}/CD1", f"{WHITE_ALBUM}/CD2", f"{DISCS}/Set Disc 2"],
)
def test_the_folders_of_an_album_after_its_first_are_not_in_the_tree(
    extended: Areas, folder: str
) -> None:
    inbox = _inbox(extended.client())

    assert folder not in _folders(inbox.folders)


def test_a_folder_that_starts_an_album_it_splits_is_in_the_tree_but_cannot_be_chosen(
    extended: Areas,
) -> None:
    inbox = _inbox(extended.client())

    first = _folders(inbox.folders)[f"{DISCS}/Set Disc 1"]

    assert (first.importable, first.albums) == (False, [])


def test_the_sibling_discs_are_one_album_marked_at_its_first_disc(extended: Areas) -> None:
    inbox = _inbox(extended.client())

    first = _folders(inbox.folders)[f"{DISCS}/Set Disc 1"]

    assert first.album is not None
    assert inbox.albums[first.album].folders == [f"{DISCS}/Set Disc 1", f"{DISCS}/Set Disc 2"]
    assert inbox.albums[first.album].disc_count == 2


def test_an_album_of_tracks_loose_in_the_inbox_is_marked_at_the_inbox(areas: Areas) -> None:
    empty = areas.inbox.parent / "loose"
    build_inbox(empty, [InboxFile("01 A.mp3", "mp3", title="A", artist="L", album="Loose")])

    inbox = _inbox(Areas(config=areas.config, music=areas.music, inbox=empty).client())

    [root] = inbox.folders
    assert (root.path, root.album, root.importable, root.folders) == (".", 0, False, [])
    assert inbox.albums[0].folders == ["."]


def test_sibling_discs_at_the_top_of_the_inbox_are_one_album_that_cannot_be_chosen(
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
    assert (first.path, first.importable) == ("Set Disc 1", False)
    assert inbox.albums[first.album].folders == ["Set Disc 1", "Set Disc 2"]


@pytest.mark.parametrize("folder", [".", VARIOUS, WHITE_ALBUM, DISCS, DUMMY])
def test_importing_a_folder_finds_the_albums_the_listing_gives_it(
    extended: Areas, folder: str
) -> None:
    inbox = _inbox(extended.client())
    listed = (
        inbox.albums
        if folder == "."
        else [inbox.albums[i] for i in _folders(inbox.folders)[folder].albums]
    )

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


def test_an_inbox_that_is_not_configured_is_refused(areas: Areas) -> None:
    locations = Locations(config_dir=areas.config, music_dir=areas.music, inbox_dir=None)
    client = TestClient(create_app(static_dir=None, locations=locations))

    response = client.get("/api/inbox")

    assert response.status_code == 503
    assert response.json() == {
        "error": "inbox_dir_not_configured",
        "message": "No inbox directory is configured: set BEETS_UI_INBOX_DIR.",
    }


def test_an_inbox_that_does_not_exist_is_refused_without_its_path(
    areas: Areas, tmp_path: Path
) -> None:
    mistyped = tmp_path / "mistyped"

    response = (
        Areas(config=areas.config, music=areas.music, inbox=mistyped).client().get("/api/inbox")
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": "inbox_dir_not_found",
        "message": "The inbox directory does not exist or is not an accessible directory.",
    }
    assert str(tmp_path) not in response.text
    assert not mistyped.exists()


def test_the_inbox_is_listed_without_a_library(areas: Areas) -> None:
    areas.library.unlink()

    assert len(_inbox(areas.client()).albums) == 4


def test_an_empty_inbox_has_no_albums_or_folders(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()

    assert list_inbox(inbox) == Inbox(albums=[], left_out=[], folders=[])
