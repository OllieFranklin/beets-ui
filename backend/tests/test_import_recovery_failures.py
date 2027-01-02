"""Cleaning up a half-imported album when something fails: the import itself,
which cleans up at once, or the cleanup, which then refuses imports until a
restart cleans up. Restarts are simulated as in test_import_recovery.py.
"""

import os
import sqlite3
from contextlib import ExitStack, closing
from datetime import UTC, datetime
from typing import Self, override
lazy from pathlib import Path

import pytest

from beets_ui.library import backup, saving
from beets_ui.library.saving import RECORD_NAME
from beets_ui.models.imports import ImportFailed
from beets_ui.models.interrupted import InterruptedAlbum
from tests.importing import (
    LIBRARY_AS_READ,
    PASTEL_BLUES_COPIES,
    Areas,
    Held,
    album_count,
    cleanup_backups,
    files,
    import_as_is,
    interrupted_album,
    settle,
    start_and_hold,
    tracks,
)
from tests.permissions import read_only
from tests.seed import (
    DUMMY,
    PASTEL_BLUES,
)


def _fail_after_the_first_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail the import once Beets has copied a file and it is recorded."""
    copied = saving.SavingRecorder.copied

    def fail(recorder: saving.SavingRecorder, source: bytes, destination: bytes) -> None:
        copied(recorder, source, destination)
        msg = "copying failed"
        raise RuntimeError(msg)

    monkeypatch.setattr(saving.SavingRecorder, "copied", fail)


@pytest.mark.usefixtures("short_lock_waits")
def test_a_failed_cleanup_keeps_the_record_and_refuses_imports_until_a_restart_succeeds(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = Held(monkeypatch, "copied")
    stopped = start_and_hold(areas, held, PASTEL_BLUES)
    # Another connection holds the library's write lock past SQLite's timeout.
    with closing(sqlite3.connect(areas.library)) as writer:
        _ = writer.execute("BEGIN IMMEDIATE")
        with areas.client() as client:
            health = client.get("/api/health").status_code
            failed = interrupted_album(client)
            refused = client.post("/api/import", json={"albums": [DUMMY]})
        writer.rollback()
    record_kept = (areas.config / RECORD_NAME).exists()
    backups = cleanup_backups(areas)

    with areas.client() as client:
        done = interrupted_album(client)
        tracks_read = tracks(client)
    held.release()
    _ = settle(stopped)

    assert health == 200
    assert failed.cleanup == "failed"
    assert failed.folders == [PASTEL_BLUES]
    assert failed.message == "the library could not be changed: database is locked"
    assert refused.status_code == 409
    assert refused.json() == {
        "error": "cleanup_pending",
        "message": (
            "An album an earlier import left half-imported could not be cleaned up, "
            "so it would be found as a duplicate. The import's status says why. "
            "Restart beets-ui to try again."
        ),
    }
    assert record_kept
    assert len(backups) == 1
    assert done.cleanup == "done"
    assert tracks_read == LIBRARY_AS_READ
    assert files(areas.music) == {}


def test_an_album_an_import_failure_leaves_half_imported_is_cleaned_up_at_once(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fail_after_the_first_copy(monkeypatch)
    inbox_before = files(areas.inbox)
    client = areas.client()

    status = import_as_is(client, PASTEL_BLUES)

    assert isinstance(status, ImportFailed)
    assert status.message == "RuntimeError"
    assert status.interrupted == InterruptedAlbum(
        folders=[PASTEL_BLUES],
        album_artist="Nina Simone",
        album="Pastel Blues",
        cleanup="done",
        message=None,
        replaced=[],
        leftover_folders=[],
    )
    assert tracks(client) == LIBRARY_AS_READ
    assert files(areas.music) == {}
    assert files(areas.inbox) == inbox_before
    assert len(cleanup_backups(areas)) == 1
    monkeypatch.undo()
    assert import_as_is(client, PASTEL_BLUES).status == "finished"


def test_a_backup_that_cannot_be_written_removes_nothing_and_refuses_imports(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = Held(monkeypatch, "copied")
    stopped = start_and_hold(areas, held, PASTEL_BLUES)
    copy = areas.music / PASTEL_BLUES_COPIES[0]

    with ExitStack() as running:
        with read_only(areas.config):
            # Control: fails if permissions are not enforced, e.g. when run as root.
            with pytest.raises(PermissionError):
                (areas.config / "probe").touch()
            client = running.enter_context(areas.client())
            health = client.get("/api/health").status_code
            failed = interrupted_album(client)
        refused = client.post("/api/import", json={"albums": [DUMMY]})
        albums = album_count(areas.library)
        copy_kept = copy.is_file()
        record_kept = (areas.config / RECORD_NAME).exists()
    held.release()
    _ = settle(stopped)

    assert health == 200
    assert failed.cleanup == "failed"
    assert failed.folders == [PASTEL_BLUES]
    assert failed.message is not None
    assert failed.message.startswith("the library could not be backed up: ")
    assert refused.status_code == 409
    assert refused.json()["error"] == "cleanup_pending"
    assert albums == 1
    assert copy_kept
    assert record_kept


class _FrozenClock(datetime):
    @classmethod
    @override
    def now(cls, tz: object = None) -> Self:
        return cls(2026, 12, 22, 12, 0, 0, tzinfo=UTC)


def test_cleanups_in_the_same_second_each_take_their_own_backup(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fail_after_the_first_copy(monkeypatch)
    monkeypatch.setattr(backup, "datetime", _FrozenClock)
    client = areas.client()

    first = import_as_is(client, PASTEL_BLUES)
    second = import_as_is(client, PASTEL_BLUES)

    for status in (first, second):
        assert isinstance(status, ImportFailed)
        assert status.interrupted is not None
        assert status.interrupted.cleanup == "done"
    assert [path.name for path in cleanup_backups(areas)] == [
        "library.db.2026-12-22T120000Z.before-import-cleanup.2.bak",
        "library.db.2026-12-22T120000Z.before-import-cleanup.bak",
    ]


def test_an_unreadable_record_is_moved_aside_so_imports_go_on(areas: Areas) -> None:
    (areas.config / RECORD_NAME).write_bytes(b'{"folders": ["Nina')

    with areas.client() as client:
        failed = interrupted_album(client)
        status = import_as_is(client, PASTEL_BLUES)

    assert failed.cleanup == "failed"
    assert failed.folders == []
    [aside] = areas.config.glob(f"{RECORD_NAME}.*.invalid")
    assert aside.read_bytes() == b'{"folders": ["Nina'
    assert failed.message == (
        "the record of the album could not be read, so the album was not cleaned up and "
        f"may still be in the library. The record was moved to {aside.name} in the config "
        "directory."
    )
    assert status.status == "finished"


def test_a_failure_while_beets_adds_the_album_leaves_no_part_of_it(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: object) -> None:
        msg = "adding failed"
        raise RuntimeError(msg)

    monkeypatch.setattr(saving.SavingRecorder, "added", fail)
    client = areas.client()

    status = import_as_is(client, PASTEL_BLUES)

    assert isinstance(status, ImportFailed)
    assert status.interrupted is not None
    assert status.interrupted.cleanup == "done"
    assert tracks(client) == LIBRARY_AS_READ
    assert album_count(areas.library) == 0
    assert files(areas.music) == {}


def test_a_cleanup_stopped_by_a_file_it_cannot_delete_finishes_when_run_again(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As on Windows when a player has a copy open. The album stays in the
    library until its files are gone, so the next run still finds its art.
    """
    held = Held(monkeypatch, "finished")
    stopped = start_and_hold(areas, held, PASTEL_BLUES)
    cover = areas.music / "Nina Simone" / "Pastel Blues" / "cover.jpg"
    cover.write_bytes(b"\xff\xd8")
    with closing(sqlite3.connect(areas.library)) as conn:
        _ = conn.execute("UPDATE albums SET artpath = ?", (os.fsencode(cover),))
        conn.commit()
    unlink = Path.unlink

    def locked(path: Path, *, missing_ok: bool = False) -> None:
        if path.suffix == ".mp3":
            raise PermissionError(13, "Permission denied")
        unlink(path, missing_ok=missing_ok)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", locked)
        with areas.client() as client:
            failed = interrupted_album(client)
    with areas.client() as client:
        done = interrupted_album(client)
        tracks_read = tracks(client)
    held.release()
    _ = settle(stopped)

    assert failed.cleanup == "failed"
    assert failed.message == "PermissionError: Permission denied"
    assert done.cleanup == "done"
    assert tracks_read == LIBRARY_AS_READ
    assert files(areas.music) == {}
