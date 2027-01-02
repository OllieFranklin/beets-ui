"""Edits that can't be saved when an album is kept in its review: everything
is put back as it was, and the review waits again, saying why. Edits that are
saved are in test_api_import_review_edits.py.
"""

import errno
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
lazy from collections.abc import Iterator

import pytest
lazy from fastapi.testclient import TestClient

from beets_ui.models.import_results import ImportedAlbum
from beets_ui.models.imports import ImportFinished, ImportReviewing, ImportStopped
from tests import fake_source
from tests.importing import (
    LIBRARY_AS_READ,
    PASTEL_BLUES_AS_READ,
    PASTEL_BLUES_COPIES,
    Areas,
    add_as_is_for_review,
    answer_settled,
    files,
    link_dir,
    row_paths,
    track_rows,
    tracks,
)
from tests.inbox_builder import read_tag
from tests.seed import PASTEL_BLUES
lazy from beets_ui.models.review import AlbumReview

FIRST, SECOND = PASTEL_BLUES_COPIES

EDITS: dict[str, object] = {
    "album_tags": {"album": "Blues", "label": "Philips"},
    "tracks": {FIRST: {"title": "Husband"}, SECOND: {"title": "Nobody"}},
}
"""Edits that change each file's tags and path."""

EDITED = ["Nina Simone/Blues/01 Husband.flac", "Nina Simone/Blues/02 Nobody.mp3"]


@pytest.fixture
def full_disk() -> Iterator[set[str]]:
    """File names whose tags can't be written."""
    yield fake_source.full_when_written
    fake_source.full_when_written.clear()


def _keep_failing(client: TestClient, review: AlbumReview, edits: dict[str, object]) -> AlbumReview:
    """Keep ``review``'s album with ``edits``, and return its review once it
    waits again.
    """
    status = answer_settled(client, {"action": "keep", "album": review.album, **edits})
    assert isinstance(status, ImportReviewing), status
    assert status.albums == []
    # As it was, but for the reason.
    assert status.review.model_copy(update={"save_error": None}) == review
    return status.review


def _assert_second_keep_saves(client: TestClient, areas: Areas, review: AlbumReview) -> None:
    status = answer_settled(client, {"action": "keep", "album": review.album, **EDITS})

    assert status.status == "finished", status
    [kept] = status.albums
    assert isinstance(kept, ImportedAlbum)
    assert kept.edited
    assert row_paths(areas) == EDITED
    assert sorted(path for path, kind in files(areas.music).items() if kind != "folder") == EDITED
    assert track_rows(areas, "title", "album", "label") == [
        ("Husband", "Blues", "Philips"),
        ("Nobody", "Blues", "Philips"),
    ]
    assert [read_tag(areas.music / path, "title") for path in EDITED] == ["Husband", "Nobody"]


def test_a_file_that_cannot_be_written_returns_the_review_and_a_second_keep_saves(
    areas: Areas, full_disk: set[str]
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        music, rows = files(areas.music), track_rows(areas, "title", "album", "label", "mtime")
        # The second: the first has been written by then.
        full_disk.add(Path(SECOND).name)

        failed = _keep_failing(client, review, EDITS)

        reason = f"OSError: {os.strerror(errno.ENOSPC)}"
        assert failed.save_error == (
            f"The tags of {SECOND} could not be written ({reason}). Nothing was changed."
        )
        assert files(areas.music) == music
        assert row_paths(areas) == PASTEL_BLUES_COPIES
        assert track_rows(areas, "title", "album", "label", "mtime") == rows
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]

        full_disk.clear()
        _assert_second_keep_saves(client, areas, review)


def _fail_moves_to(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Make moving a file to one called ``name`` fail: Beets moves with ``os.replace``."""
    replace = os.replace

    def failing(source: str, target: str) -> None:
        if Path(target).name == name:
            raise OSError(errno.EIO, "Input/output error")
        replace(source, target)

    monkeypatch.setattr(os, "replace", failing)


def _give_art(areas: Areas) -> None:
    """Give the album art by hand, as no plugin fetches any yet."""
    cover = areas.music / "Nina Simone" / "Pastel Blues" / "cover.jpg"
    _ = cover.write_bytes(b"an image")
    with closing(sqlite3.connect(areas.library)) as conn, conn:
        _ = conn.execute("UPDATE albums SET artpath = ?", (os.fsencode(cover),))


@pytest.mark.parametrize(
    ("stuck", "failure"),
    [
        ("02 Nobody.mp3", f"{SECOND} could not be moved"),
        # Last, once both tracks have moved and their old folder holds only the art.
        ("cover.jpg", "The album's art could not be moved"),
    ],
)
def test_a_move_that_fails_puts_every_file_back(
    areas: Areas, monkeypatch: pytest.MonkeyPatch, stuck: str, failure: str
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        _give_art(areas)
        music, rows = files(areas.music), track_rows(areas, "title", "album", "path")
        _fail_moves_to(monkeypatch, stuck)

        failed = _keep_failing(client, review, EDITS)

        monkeypatch.undo()
        assert failed.save_error is not None
        assert failed.save_error.startswith(failure)
        assert failed.save_error.endswith(". Nothing was changed.")
        assert str(areas.music) not in failed.save_error
        # The folder it was moving to is gone, and the old one is back.
        assert files(areas.music) == music
        assert track_rows(areas, "title", "album", "path") == rows


@pytest.mark.usefixtures("short_lock_waits")
@pytest.mark.parametrize("lock", ["write", "commit"])
def test_a_library_that_cannot_be_changed_puts_every_file_back(areas: Areas, lock: str) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        _give_art(areas)
        music = files(areas.music)
        with closing(sqlite3.connect(areas.library, isolation_level=None)) as other:
            if lock == "write":
                _ = other.execute("BEGIN IMMEDIATE")
            else:
                # A reader's lock lets the rows be changed, but not committed:
                # the files have been written and moved by then.
                _ = other.execute("BEGIN")
                _ = other.execute("SELECT count(*) FROM albums").fetchall()

            failed = _keep_failing(client, review, EDITS)

            _ = other.execute("ROLLBACK")
        assert failed.save_error is not None
        assert failed.save_error.startswith("The library could not be changed (")
        assert files(areas.music) == music
        assert row_paths(areas) == PASTEL_BLUES_COPIES
        assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
        # The library is not left locked. The art moves with the tracks.
        status = answer_settled(client, {"action": "keep", "album": review.album, **EDITS})
        assert status.status == "finished", status
    assert row_paths(areas) == EDITED
    assert (areas.music / "Nina Simone" / "Blues" / "cover.jpg").read_bytes() == b"an image"


@pytest.mark.parametrize("dates", [{"month": 5}, {"day": 5, "year": 1965}, {"original_day": 1}])
def test_a_date_no_file_can_hold_is_not_saved(areas: Areas, dates: dict[str, int]) -> None:
    edits = {"year": None, **dates}
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        music = files(areas.music)

        failed = _keep_failing(client, review, {"album_tags": edits})

        prefix = "original_" if "original_day" in dates else ""
        assert failed.save_error == (
            f"A file holds {prefix}day only with {prefix}month, and {prefix}month only with "
            f"{prefix}year. Nothing was changed."
        )
        assert files(areas.music) == music


def test_an_album_that_has_left_the_library_says_so(areas: Areas) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        music = files(areas.music)
        with closing(sqlite3.connect(areas.library)) as conn, conn:
            _ = conn.execute("DELETE FROM items WHERE album = 'Pastel Blues'")
            _ = conn.execute("DELETE FROM albums WHERE album = 'Pastel Blues'")

        failed = _keep_failing(client, review, EDITS)

        assert failed.save_error == ("The album is no longer in the library. Nothing was changed.")
    assert files(areas.music) == music


def test_edits_never_write_into_the_inbox_through_a_link(areas: Areas) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        link_dir(areas.music / "Linked", areas.inbox)
        inbox, rows = files(areas.inbox), row_paths(areas)

        failed = _keep_failing(client, review, {"album_tags": {"albumartist": "Linked"}})

        assert failed.save_error == (
            "A link in the music folder leads into the inbox. Nothing was changed."
        )
    assert files(areas.inbox) == inbox
    assert row_paths(areas) == rows
    assert read_tag(areas.music / FIRST, "albumartist") != "Linked"


def test_files_that_cannot_be_put_back_are_named_and_their_copies_kept(
    areas: Areas, monkeypatch: pytest.MonkeyPatch, full_disk: set[str]
) -> None:
    def failing_restore(*_args: object) -> None:
        raise OSError(errno.EIO, "Input/output error")

    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        before = (areas.music / FIRST).read_bytes()
        full_disk.add(Path(SECOND).name)
        monkeypatch.setattr("beets_ui.library.edit_undo.shutil.move", failing_restore)

        status = answer_settled(client, {"action": "keep", "album": review.album, **EDITS})

        monkeypatch.undo()
    assert isinstance(status, ImportReviewing)
    [kept] = areas.music.glob(".beets-ui-edit-*")
    assert status.review.save_error is not None
    assert status.review.save_error.endswith(
        f". These files could not be put back as they were: {FIRST}, {SECOND}. Copies of them "
        f"from before are in {kept.name} in the music folder."
    )
    assert before in [file.read_bytes() for file in kept.iterdir()]


@pytest.mark.usefixtures("short_lock_waits")
def test_art_that_cannot_be_put_back_is_named_and_its_copy_kept(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    move = shutil.move

    def failing(source: Path, target: Path) -> None:
        if target.name == "cover.jpg":
            raise OSError(errno.EIO, "Input/output error")
        _ = move(source, target)

    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        _give_art(areas)
        monkeypatch.setattr("beets_ui.library.edit_undo.shutil.move", failing)
        with closing(sqlite3.connect(areas.library, isolation_level=None)) as other:
            # Only the commit fails, after the art has moved.
            _ = other.execute("BEGIN")
            _ = other.execute("SELECT count(*) FROM albums").fetchall()

            status = answer_settled(client, {"action": "keep", "album": review.album, **EDITS})

            _ = other.execute("ROLLBACK")
        monkeypatch.undo()
    assert isinstance(status, ImportReviewing)
    [kept] = areas.music.glob(".beets-ui-edit-*")
    assert status.review.save_error is not None
    assert status.review.save_error.endswith(
        ". These files could not be put back as they were: Nina Simone/Pastel Blues/cover.jpg. "
        f"Copies of them from before are in {kept.name} in the music folder."
    )
    assert [file.read_bytes() for file in kept.iterdir()] == [b"an image"]
    assert row_paths(areas) == PASTEL_BLUES_COPIES


def test_a_moved_file_that_cannot_be_deleted_is_named_though_the_original_is_back(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    unlink = Path.unlink

    def failing(self: Path, *, missing_ok: bool = False) -> None:
        if self.name == "01 Husband.flac":
            raise OSError(errno.EIO, "Input/output error")
        unlink(self, missing_ok=missing_ok)

    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        before = {path: (areas.music / path).read_bytes() for path in PASTEL_BLUES_COPIES}
        _fail_moves_to(monkeypatch, "02 Nobody.mp3")
        monkeypatch.setattr(Path, "unlink", failing)

        status = answer_settled(client, {"action": "keep", "album": review.album, **EDITS})

        monkeypatch.undo()
    assert isinstance(status, ImportReviewing)
    assert status.review.save_error is not None
    assert status.review.save_error.endswith(
        "). These files, made by moving the album's, could not be deleted: "
        "Nina Simone/Blues/01 Husband.flac."
    )
    assert {path: (areas.music / path).read_bytes() for path in PASTEL_BLUES_COPIES} == before
    assert list(areas.music.glob(".beets-ui-edit-*")) == []


class _BrokenConnection:
    """A connection that can neither commit nor roll back."""

    @classmethod
    def of(cls, *_library: object) -> _BrokenConnection:
        return cls()

    def commit(self) -> None:
        msg = "disk I/O error"
        raise sqlite3.OperationalError(msg)

    def rollback(self) -> None:
        self.commit()


def test_a_library_that_cannot_be_rolled_back_still_puts_every_file_back(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        music, rows = files(areas.music), track_rows(areas, "title", "album", "path")
        monkeypatch.setattr(
            "beets_ui.library.beets_db.ScopedBeetsLibrary.sqlite_connection",
            _BrokenConnection.of,
        )

        failed = _keep_failing(client, review, EDITS)

        monkeypatch.undo()
        assert failed.save_error == (
            "The library could not be changed (OperationalError). Nothing was changed."
        )
        assert files(areas.music) == music
        assert track_rows(areas, "title", "album", "path") == rows
        _assert_second_keep_saves(client, areas, review)


def test_copies_are_kept_when_putting_files_back_fails_unexpectedly(
    areas: Areas, monkeypatch: pytest.MonkeyPatch, full_disk: set[str]
) -> None:
    def failing(*_args: object) -> None:
        msg = "unexpected"
        raise RuntimeError(msg)

    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        before = (areas.music / FIRST).read_bytes()
        full_disk.add(Path(SECOND).name)
        monkeypatch.setattr("beets_ui.library.review_edits.put_back", failing)

        status = answer_settled(client, {"action": "keep", "album": review.album, **EDITS})

        monkeypatch.undo()
    assert isinstance(status, ImportReviewing), status
    [kept] = areas.music.glob(".beets-ui-edit-*")
    assert status.review.save_error == (
        f"The edits could not be saved (OSError: {os.strerror(errno.ENOSPC)}). "
        "The album's files may not all be as they were. "
        f"Copies of them from before are in {kept.name} in the music folder."
    )
    assert before in [file.read_bytes() for file in kept.iterdir()]


@pytest.fixture
def failing_once_moved() -> Iterator[set[str]]:
    """File names a plugin fails for once a file has been moved to one."""
    yield fake_source.fail_once_moved
    fake_source.fail_once_moved.clear()


@pytest.mark.parametrize(
    ("there", "moved_to"),
    [
        ([], "01 Husband.flac"),
        # Beets picks a name of its own if the one it wants is taken.
        ([EDITED[0]], "01 Husband.1.flac"),
    ],
)
def test_a_file_moved_before_its_move_fails_is_deleted_but_never_one_already_there(
    areas: Areas, failing_once_moved: set[str], there: list[str], moved_to: str
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        for path in there:
            (areas.music / path).parent.mkdir()
            _ = (areas.music / path).write_bytes(b"another file")
        music = files(areas.music)
        failing_once_moved.add(moved_to)

        failed = _keep_failing(client, review, EDITS)

        assert failed.save_error is not None
        assert failed.save_error.startswith(f"{FIRST} could not be moved (")
        assert failed.save_error.endswith(". Nothing was changed.")
        assert files(areas.music) == music


def test_an_edit_to_a_track_the_library_no_longer_has_is_not_dropped(areas: Areas) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        music = files(areas.music)
        with closing(sqlite3.connect(areas.library)) as conn, conn:
            _ = conn.execute("DELETE FROM items WHERE title LIKE 'Nobody%'")

        failed = _keep_failing(client, review, EDITS)

        assert failed.save_error == (
            f"The library no longer has these tracks: {SECOND}. Nothing was changed."
        )
    assert files(areas.music) == music
    assert track_rows(areas, "title", "album") == [("Be My Husband", "Pastel Blues")]


@pytest.mark.parametrize(
    ("action", "status_name", "result"),
    [("stop", "stopped", "imported"), ("remove", "finished", "removed")],
)
def test_stopping_or_removing_discards_edits_that_were_not_saved(
    areas: Areas, full_disk: set[str], action: str, status_name: str, result: str
) -> None:
    with areas.client() as client:
        review = add_as_is_for_review(client, PASTEL_BLUES).review
        music = files(areas.music)
        full_disk.add(Path(SECOND).name)
        _ = _keep_failing(client, review, EDITS)
        full_disk.clear()

        status = answer_settled(client, {"action": action, "album": review.album})

        assert isinstance(status, ImportFinished | ImportStopped)
        assert status.status == status_name
        [album] = status.albums
        assert album.result == result
        if isinstance(album, ImportedAlbum):
            assert not album.edited
            assert files(areas.music) == music
            assert tracks(client) == [*LIBRARY_AS_READ, *PASTEL_BLUES_AS_READ]
        else:
            assert files(areas.music) == {}
            assert tracks(client) == LIBRARY_AS_READ
