"""Reviews and removals that fail part way: what is kept, what is deleted,
and what the import reports. The reviews themselves are in
test_api_import_review.py. Each test runs the app's lifespan
(``with client``), as in test_api_import_answers.py.
"""

import dataclasses
import errno
import sqlite3
from contextlib import closing
from pathlib import Path, PurePosixPath
from typing import Literal
lazy from collections.abc import Iterator

import pytest
lazy from fastapi.testclient import TestClient

from beets_ui.models.duplicates import AlbumName
from beets_ui.models.import_results import FailedAlbum, LeftFile, RemovedAlbum
from beets_ui.models.imports import ImportFailed
from beets_ui.models.left_out import LeftOutFile
from beets_ui.models.review import AlbumReview, TagComparison
from tests import fake_source
from tests.importing import (
    LIBRARY_AS_READ,
    PASTEL_BLUES_AS_READ,
    PASTEL_BLUES_COPIES,
    Areas,
    add_as_is_for_review,
    album_count,
    answer_settled,
    files,
    import_as_is,
    link_dir,
    reviewing,
    start_waiting,
    tracks,
)
from tests.inbox_builder import build_inbox
from tests.seed import AGAETIS_BYRJUN, INBOX_FILES, PASTEL_BLUES

PASTEL_BLUES_COVER = [LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")]


def _failed(
    failure: Literal["review_unavailable", "removal_failed", "album_gone"],
    *,
    in_library: bool,
    files_left: list[LeftFile] | None = None,
    replaced: list[AlbumName] | None = None,
    album_id: int = 1,
) -> FailedAlbum:
    """Pastel Blues' result, once added as it is, when its review or removal failed."""
    return FailedAlbum(
        result="failed",
        folders=[PASTEL_BLUES],
        left_out=PASTEL_BLUES_COVER,
        failure=failure,
        in_library=in_library,
        album_id=album_id if in_library else None,
        files_left=files_left or [],
        replaced=replaced or [],
    )


def _music_files(areas: Areas) -> list[str]:
    return sorted(path for path, kind in files(areas.music).items() if kind != "folder")


def test_an_album_added_with_its_files_own_tags_names_no_release_though_its_files_do(
    areas: Areas,
) -> None:
    build_inbox(
        areas.inbox,
        [
            dataclasses.replace(file, other={"mb_albumid": "from-the-files"})
            for file in INBOX_FILES
            if file.path.startswith(f"{PASTEL_BLUES}/") and file.format != "not_audio"
        ],
    )
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review

    assert review.release_id is None


_FIRST = PurePosixPath(PASTEL_BLUES_COPIES[0]).name
"""The file name of Pastel Blues' first track, in the inbox and the library."""


@pytest.fixture
def spoiling() -> Iterator[dict[str, list[Path]]]:
    """Files to spoil once Beets writes a copy's tags
    (:data:`tests.fake_source.spoil_when_written`).
    """
    yield fake_source.spoil_when_written
    fake_source.spoil_when_written.clear()


def _review_applied(client: TestClient) -> AlbumReview:
    """Import Pastel Blues, and add it with its close match, which writes
    its files' tags.
    """
    waiting = start_waiting(client, PASTEL_BLUES)
    return reviewing(
        client,
        {"action": "apply", "album": waiting.question.album, "revision": 1, "candidate": 0},
    ).review


def _tag(tags: list[TagComparison], name: str) -> TagComparison | None:
    return next((tag for tag in tags if tag.tag == name), None)


@pytest.mark.parametrize(
    ("spoiled", "original_error", "copy_error"),
    [
        (["copy"], None, "ReadError"),
        (["original"], "ReadError", None),
        (["original", "copy"], "ReadError", "ReadError"),
    ],
)
def test_a_track_whose_files_cannot_both_be_read_shows_no_change(
    areas: Areas,
    spoiling: dict[str, list[Path]],
    spoiled: list[str],
    original_error: str | None,
    copy_error: str | None,
) -> None:
    where = {"original": areas.inbox / PASTEL_BLUES, "copy": areas.music / PASTEL_BLUES_COPIES[0]}
    spoiling[_FIRST] = [
        where["original"] / _FIRST if side == "original" else where["copy"] for side in spoiled
    ]
    with areas.client() as client:
        review = _review_applied(client)

        first, second = review.tracks
        assert (first.original_error, first.copy_error) == (original_error, copy_error)
        # Not a tag added or removed: a file that was not read has no values to compare.
        assert first.tags == []
        assert (second.original_error, second.copy_error) == (None, None)
        assert second.tags
        # The album's tags, from the track whose files were both read.
        assert _tag(review.tags, "album") == TagComparison(
            tag="album", before="Pastel Blues", now="Pastel Blues", change="unchanged"
        )
        assert _tag(review.tags, "mb_albumid") == TagComparison(
            tag="mb_albumid", before=None, now="fake-pastel-blues", change="added"
        )
        # Matched to a release, though the first copy, with its ID, may not be read.
        assert review.release_id == "fake-pastel-blues"
        # The album was saved all the same, and can still be kept.
        status = answer_settled(client, {"action": "keep", "album": review.album})
        assert status.status == "finished"


def test_an_album_none_of_whose_tracks_can_be_read_both_ways_shows_no_change(
    areas: Areas, spoiling: dict[str, list[Path]]
) -> None:
    # Each spoiled once its own tags are written. The release spells the
    # second title with a typographic apostrophe.
    folder = areas.music / "Nina Simone" / "Pastel Blues"
    for name in [_FIRST, "02 Nobody Knows You When You\u2019re Down and Out.mp3"]:
        spoiling[name] = [folder / name]
    with areas.client() as client:
        review = _review_applied(client)

    assert review.tags == []
    assert [(track.copy_error, track.tags) for track in review.tracks] == [("ReadError", [])] * 2


def test_a_review_that_cannot_be_built_fails_the_import_and_keeps_the_album(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_review(*_args: object) -> None:
        raise RuntimeError

    monkeypatch.setattr("beets_ui.library.album_task.album_review", failing_review)
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)

        status = answer_settled(
            client, {"action": "as_is", "album": waiting.question.album, "revision": 1}
        )

        assert isinstance(status, ImportFailed)
        assert status.message == (
            "Nina Simone - Pastel Blues was added to the library, and stays there, "
            "but its review could not be shown: RuntimeError"
        )
        assert status.albums == [_failed("review_unavailable", in_library=True)]
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
    assert _music_files(areas) == sorted(PASTEL_BLUES_COPIES)


def test_a_removal_that_cannot_read_the_library_changes_nothing(areas: Areas) -> None:
    with areas.client() as client:
        reviewing_now = add_as_is_for_review(client, PASTEL_BLUES)
        music = files(areas.music)
        # Another album's track that the library cannot read.
        with closing(sqlite3.connect(areas.library)) as conn, conn:
            _ = conn.execute("UPDATE items SET path = NULL WHERE title = 'Hey Jude'")

        status = answer_settled(client, {"action": "remove", "album": reviewing_now.review.album})

        assert isinstance(status, ImportFailed)
        assert status.message == (
            "The album could not be removed: ValidationError. Nothing was changed."
        )
        assert status.albums == [_failed("removal_failed", in_library=True)]
    assert album_count(areas.library) == 1
    assert files(areas.music) == music


def test_removing_an_album_that_already_left_the_library_says_so_and_deletes_nothing(
    areas: Areas,
) -> None:
    with areas.client() as client:
        reviewing_now = add_as_is_for_review(client, PASTEL_BLUES)
        with closing(sqlite3.connect(areas.library)) as conn, conn:
            _ = conn.execute("DELETE FROM items WHERE album = 'Pastel Blues'")
            _ = conn.execute("DELETE FROM albums WHERE album = 'Pastel Blues'")

        status = answer_settled(client, {"action": "remove", "album": reviewing_now.review.album})

        assert isinstance(status, ImportFailed)
        assert status.message == (
            "The album had already left the library, so none of its files were deleted. "
            "They may still be in the music folder."
        )
        assert status.albums == [_failed("album_gone", in_library=False)]
    assert _music_files(areas) == sorted(PASTEL_BLUES_COPIES)


def test_a_removal_skips_a_copy_already_gone_and_deletes_the_rest(areas: Areas) -> None:
    with areas.client() as client:
        reviewing_now = add_as_is_for_review(client, PASTEL_BLUES)
        (areas.music / PASTEL_BLUES_COPIES[0]).unlink()

        status = answer_settled(client, {"action": "remove", "album": reviewing_now.review.album})

        assert status.status == "finished"
        assert status.albums == [
            RemovedAlbum(
                result="removed", folders=[PASTEL_BLUES], left_out=PASTEL_BLUES_COVER, replaced=[]
            )
        ]
        assert tracks(client) == LIBRARY_AS_READ
    assert files(areas.music) == {}


def test_a_removal_names_every_copy_it_cannot_reach(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    unlink = Path.unlink
    names = {PurePosixPath(copy).name for copy in PASTEL_BLUES_COPIES}

    def unreachable(path: Path, *, missing_ok: bool = False) -> None:
        if path.name in names:
            raise OSError(errno.EIO, "Input/output error")
        unlink(path, missing_ok=missing_ok)

    with areas.client() as client:
        reviewing_now = add_as_is_for_review(client, PASTEL_BLUES)
        monkeypatch.setattr(Path, "unlink", unreachable)

        status = answer_settled(client, {"action": "remove", "album": reviewing_now.review.album})

        monkeypatch.undo()
        assert isinstance(status, ImportFailed)
        assert status.message == (
            "The album was removed from the library, but not all its files were deleted "
            "(OSError: Input/output error). Files left in the music folder: "
            f"{PASTEL_BLUES_COPIES[0]}, {PASTEL_BLUES_COPIES[1]}."
        )
        assert status.albums == [
            _failed(
                "removal_failed",
                in_library=False,
                files_left=[
                    LeftFile(path=copy, reason="not_deleted", error="OSError: Input/output error")
                    for copy in PASTEL_BLUES_COPIES
                ],
            )
        ]
        assert tracks(client) == LIBRARY_AS_READ
    assert _music_files(areas) == sorted(PASTEL_BLUES_COPIES)


def test_a_removal_that_cannot_delete_a_file_fails_the_import_and_names_it(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    unlink = Path.unlink
    stuck = PurePosixPath(PASTEL_BLUES_COPIES[1]).name

    def failing_unlink(path: Path, *, missing_ok: bool = False) -> None:
        if path.name == stuck:
            raise PermissionError(errno.EACCES, "Permission denied")
        unlink(path, missing_ok=missing_ok)

    with areas.client() as client:
        reviewing = add_as_is_for_review(client, PASTEL_BLUES)
        monkeypatch.setattr(Path, "unlink", failing_unlink)

        status = answer_settled(client, {"action": "remove", "album": reviewing.review.album})

        monkeypatch.undo()
        assert isinstance(status, ImportFailed)
        assert status.message == (
            "The album was removed from the library, but not all its files were deleted "
            f"(PermissionError: Permission denied). Files left in the music folder: "
            f"{PASTEL_BLUES_COPIES[1]}."
        )
        assert status.albums == [
            _failed(
                "removal_failed",
                in_library=False,
                files_left=[
                    LeftFile(
                        path=PASTEL_BLUES_COPIES[1],
                        reason="not_deleted",
                        error="PermissionError: Permission denied",
                    )
                ],
            )
        ]
        assert status.interrupted is None
        # No album is left whose files are gone.
        assert tracks(client) == LIBRARY_AS_READ
    assert album_count(areas.library) == 0
    assert [path for path, kind in files(areas.music).items() if kind != "folder"] == [
        PASTEL_BLUES_COPIES[1]
    ]


@pytest.mark.usefixtures("short_lock_waits")
def test_a_removal_that_cannot_change_the_library_fails_the_import_and_deletes_nothing(
    areas: Areas,
) -> None:
    with areas.client() as client:
        reviewing = add_as_is_for_review(client, PASTEL_BLUES)
        music = files(areas.music)
        with closing(sqlite3.connect(areas.library, isolation_level=None)) as writer:
            _ = writer.execute("BEGIN IMMEDIATE")

            status = answer_settled(client, {"action": "remove", "album": reviewing.review.album})

            _ = writer.execute("ROLLBACK")
        assert isinstance(status, ImportFailed)
        assert status.message.startswith("The album could not be removed from the library: ")
        assert status.message.endswith(". Nothing was changed.")
        assert status.albums == [_failed("removal_failed", in_library=True)]
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
    assert album_count(areas.library) == 1
    assert files(areas.music) == music


def test_a_removal_names_copies_kept_because_a_link_leads_out_of_the_music_folder(
    areas: Areas, tmp_path: Path
) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    link_dir(areas.music / "Nina Simone", outside)
    with areas.client() as client:
        reviewing_now = add_as_is_for_review(client, PASTEL_BLUES)

        status = answer_settled(client, {"action": "remove", "album": reviewing_now.review.album})

        assert isinstance(status, ImportFailed)
        assert status.message == (
            "The album was removed from the library, but not all its files were deleted "
            "(a file is outside the music folder, through a link). Files left in the "
            f"music folder: {PASTEL_BLUES_COPIES[0]}, {PASTEL_BLUES_COPIES[1]}."
        )
        assert status.albums == [
            _failed(
                "removal_failed",
                in_library=False,
                files_left=[
                    LeftFile(path=copy, reason="outside_music", error=None)
                    for copy in PASTEL_BLUES_COPIES
                ],
            )
        ]
        assert str(tmp_path) not in status.message
        assert tracks(client) == LIBRARY_AS_READ
    # Never deleted through the link.
    assert sorted(path.name for path in (outside / "Pastel Blues").iterdir()) == sorted(
        PurePosixPath(copy).name for copy in PASTEL_BLUES_COPIES
    )


@pytest.mark.usefixtures("short_lock_waits")
def test_a_removal_whose_commit_fails_keeps_the_album_and_deletes_nothing(
    areas: Areas,
) -> None:
    with areas.client() as client:
        waiting_review = add_as_is_for_review(client, PASTEL_BLUES)
        music = files(areas.music)
        # A reader's lock lets the rows be deleted, but not the deletion committed.
        with closing(sqlite3.connect(areas.library, isolation_level=None)) as reader:
            _ = reader.execute("BEGIN")
            _ = reader.execute("SELECT count(*) FROM albums").fetchall()

            status = answer_settled(
                client, {"action": "remove", "album": waiting_review.review.album}
            )

            _ = reader.execute("ROLLBACK")
        assert isinstance(status, ImportFailed)
        assert status.message == (
            "The album could not be removed from the library: OperationalError. "
            "Nothing was changed."
        )
        assert status.albums == [_failed("removal_failed", in_library=True)]
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
        # The library is not left locked: the next import adds its album.
        _ = import_as_is(client, AGAETIS_BYRJUN)
    assert album_count(areas.library) == 2
    # Pastel Blues' files are all still there.
    assert music.items() <= files(areas.music).items()


def test_a_failed_removal_names_the_album_it_replaced(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    unlink = Path.unlink
    stuck = PurePosixPath(PASTEL_BLUES_COPIES[1]).name

    def failing_unlink(path: Path, *, missing_ok: bool = False) -> None:
        if path.name == stuck:
            raise PermissionError(errno.EACCES, "Permission denied")
        unlink(path, missing_ok=missing_ok)

    with areas.client() as client:
        _ = import_as_is(client, PASTEL_BLUES)
        waiting = start_waiting(client, PASTEL_BLUES)
        waiting_review = reviewing(
            client,
            {
                "action": "as_is",
                "album": waiting.question.album,
                "revision": 1,
                "duplicate_action": "replace",
            },
        )
        monkeypatch.setattr(Path, "unlink", failing_unlink)

        status = answer_settled(client, {"action": "remove", "album": waiting_review.review.album})

        monkeypatch.undo()
    assert isinstance(status, ImportFailed)
    assert status.albums == [
        _failed(
            "removal_failed",
            in_library=False,
            files_left=[
                LeftFile(
                    path=PASTEL_BLUES_COPIES[1],
                    reason="not_deleted",
                    error="PermissionError: Permission denied",
                )
            ],
            replaced=[AlbumName(album_id=1, album_artist="Nina Simone", album="Pastel Blues")],
        )
    ]
