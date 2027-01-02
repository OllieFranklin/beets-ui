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
lazy from collections.abc import Iterator

import pytest

from beets_ui.models.import_results import RemovedAlbum
from beets_ui.models.imports import ImportFailed
from beets_ui.models.left_out import LeftOutFile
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
    link_dir,
    reviewing,
    start_waiting,
    tracks,
)
from tests.inbox_builder import build_inbox
from tests.seed import INBOX_FILES, PASTEL_BLUES

PASTEL_BLUES_COVER = [LeftOutFile(path=f"{PASTEL_BLUES}/cover.jpg", reason="not_audio")]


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


@pytest.fixture
def spoiled_first_copy() -> Iterator[None]:
    """Pastel Blues' first library copy, spoiled once Beets writes its tags."""
    fake_source.spoiled_copies.add(PurePosixPath(PASTEL_BLUES_COPIES[0]).name)
    yield
    fake_source.spoiled_copies.clear()


@pytest.mark.usefixtures("spoiled_first_copy")
def test_a_copy_that_cannot_be_read_is_reviewed_without_its_tags_now(areas: Areas) -> None:
    with areas.client() as client:
        waiting = start_waiting(client, PASTEL_BLUES)
        review = reviewing(
            client,
            {"action": "apply", "album": waiting.question.album, "revision": 1, "candidate": 0},
        ).review

        # Matched to a release, though the first copy, with its ID, cannot be read.
        assert review.release_id == "fake-pastel-blues"
        first, second = review.tracks
        assert first.copy_error == "ReadError"
        assert first.tags
        assert all(tag.now is None for tag in first.tags)
        assert second.copy_error is None
        assert any(tag.now is not None for tag in second.tags)
        # The album was saved all the same, and can still be kept.
        status = answer_settled(client, {"action": "keep", "album": review.album})
        assert status.status == "finished"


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
            "The album could not be removed, and nothing was changed: ValidationError"
        )
    assert album_count(areas.library) == 1
    assert files(areas.music) == music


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
        assert str(tmp_path) not in status.message
        assert tracks(client) == LIBRARY_AS_READ
    # Never deleted through the link.
    assert sorted(path.name for path in (outside / "Pastel Blues").iterdir()) == sorted(
        PurePosixPath(copy).name for copy in PASTEL_BLUES_COPIES
    )
