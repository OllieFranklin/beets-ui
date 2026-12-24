"""Cleaning up an album an import left half-imported, at the next startup.

Beets adds an album to the library, then copies its files; a restart in
between leaves it half-imported. A restart is simulated by holding the
import's thread where the process would have stopped (tests.importing.Held),
and starting a second app on the same areas. When released, the held import
fails, as one that is stopped would. Cleanups that fail, and failures during
an import, are in test_import_recovery_failures.py.
"""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
lazy from pathlib import Path

lazy import pytest

from beets_ui.library import saving
from beets_ui.library.saving import RECORD_NAME
from beets_ui.models.imports import (
    InterruptedAlbum,
)
from tests.importing import (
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
from tests.seed import (
    DUMMY,
    PASTEL_BLUES,
)


def test_an_album_a_restart_left_half_copied_is_cleaned_up_at_startup(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    inbox_before = files(areas.inbox)
    tracks_before = tracks(areas.client())
    held = Held(monkeypatch, "copied")
    stopped = start_and_hold(areas, held, PASTEL_BLUES)
    # The first file is copied; the second, cut off half-way.
    partial = areas.music / PASTEL_BLUES_COPIES[1]
    partial.write_bytes(b"ID3")
    assert (areas.music / PASTEL_BLUES_COPIES[0]).is_file()
    assert album_count(areas.library) == 1

    with areas.client() as client:
        interrupted = interrupted_album(client)
        tracks_read = tracks(client)
        health = client.get("/api/health").status_code
    held.release()
    _ = settle(stopped)

    assert interrupted == InterruptedAlbum(
        folders=[PASTEL_BLUES],
        album_artist="Nina Simone",
        album="Pastel Blues",
        cleanup="done",
        message=None,
        replaced=[],
        leftover_folders=["Nina Simone/Pastel Blues"],
    )
    assert health == 200
    assert tracks_read == tracks_before
    # The recorded copy is deleted. The copy cut off half-way is not recorded,
    # so it is left, and its folder reported.
    assert files(areas.music) == {
        "Nina Simone": "folder",
        "Nina Simone/Pastel Blues": "folder",
        PASTEL_BLUES_COPIES[1]: hashlib.sha256(b"ID3").hexdigest(),
    }
    assert not (areas.config / RECORD_NAME).exists()
    [backup] = cleanup_backups(areas)
    assert album_count(backup) == 1
    assert files(areas.inbox) == inbox_before


def test_an_album_cleaned_up_at_startup_can_be_imported_again(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = Held(monkeypatch, "copied")
    stopped = start_and_hold(areas, held, PASTEL_BLUES)
    with areas.client() as client:
        held.release()
        _ = settle(stopped)
        monkeypatch.undo()

        status = import_as_is(client, PASTEL_BLUES)

    assert status.status == "finished"
    assert [album.result for album in status.albums] == ["imported"]
    assert sorted(path for path, kind in files(areas.music).items() if kind != "folder") == (
        PASTEL_BLUES_COPIES
    )


def test_an_album_a_restart_left_unfinished_after_copying_is_cleaned_up(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After Beets stored the copies' paths, before the import_task_files
    handlers had finished.
    """
    tracks_before = tracks(areas.client())
    held = Held(monkeypatch, "finished")
    stopped = start_and_hold(areas, held, PASTEL_BLUES)
    assert len(tracks(areas.client())) == len(tracks_before) + 2
    # Cover art, as fetchart would save it.
    cover = areas.music / "Nina Simone" / "Pastel Blues" / "cover.jpg"
    cover.write_bytes(b"\xff\xd8")
    with closing(sqlite3.connect(areas.library)) as conn:
        _ = conn.execute("UPDATE albums SET artpath = ?", (os.fsencode(cover),))
        conn.commit()

    with areas.client() as client:
        interrupted = interrupted_album(client)
        tracks_read = tracks(client)
    held.release()
    _ = settle(stopped)

    assert interrupted.cleanup == "done"
    assert interrupted.folders == [PASTEL_BLUES]
    assert interrupted.leftover_folders == []
    assert tracks_read == tracks_before
    # The copies and the art file are deleted, and the folders left empty
    # are removed.
    assert files(areas.music) == {}


def test_the_interrupted_album_is_reported_until_the_next_import_starts(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = Held(monkeypatch, "finished")
    stopped = start_and_hold(areas, held, PASTEL_BLUES)
    with areas.client() as client:
        held.release()
        _ = settle(stopped)
        monkeypatch.undo()
        first = interrupted_album(client)
        second = interrupted_album(client)

        status = import_as_is(client, DUMMY)

    assert first == second
    assert status.status == "finished"
    assert areas.client().get("/api/import").json() is None


def test_a_record_written_before_beets_added_the_album_removes_nothing(areas: Areas) -> None:
    """A restart between writing the record and Beets committing the album:
    the record names no album, or one the library does not have.
    """
    library = tracks(areas.client())
    recorder = saving.SavingRecorder(areas.config / RECORD_NAME, [PASTEL_BLUES])
    recorder.added(album_id=7, album_artist="Nina Simone", album="Pastel Blues")

    with areas.client() as client:
        interrupted = interrupted_album(client)
        tracks_read = tracks(client)

    assert interrupted == InterruptedAlbum(
        folders=[PASTEL_BLUES],
        album_artist="Nina Simone",
        album="Pastel Blues",
        cleanup="done",
        message=None,
        replaced=[],
        leftover_folders=[],
    )
    assert tracks_read == library
    assert not (areas.config / RECORD_NAME).exists()


def test_cleanup_deletes_no_file_outside_the_music_area_or_that_another_album_uses(
    areas: Areas, tmp_path: Path
) -> None:
    client = areas.client()
    _ = import_as_is(client, PASTEL_BLUES)
    music_before = files(areas.music)
    inbox_before = files(areas.inbox)
    outside = tmp_path / "outside.mp3"
    outside.write_bytes(b"ID3")
    recorder = saving.SavingRecorder(areas.config / RECORD_NAME, [DUMMY])
    for path in (
        areas.music / PASTEL_BLUES_COPIES[0],
        areas.inbox / PASTEL_BLUES / "01 Be My Husband.flac",
        outside,
        areas.music / ".." / "outside.mp3",
    ):
        recorder.copied(os.fsencode(areas.inbox / DUMMY / "x.mp3"), os.fsencode(path))

    with areas.client() as restarted:
        interrupted = interrupted_album(restarted)
        tracks_read = tracks(restarted)

    assert interrupted.cleanup == "done"
    assert len(tracks_read) == 3
    assert files(areas.music) == music_before
    assert files(areas.inbox) == inbox_before
    assert outside.read_bytes() == b"ID3"


def test_a_copy_beets_gave_a_suffixed_name_is_deleted_and_the_file_in_its_way_kept(
    areas: Areas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Beets adds a suffix when the path is taken, so the cleanup deletes the
    copy the record lists, never the path the path format gives.
    """
    in_the_way = areas.music / PASTEL_BLUES_COPIES[0]
    in_the_way.parent.mkdir(parents=True)
    in_the_way.write_bytes(b"someone else's")
    suffixed = in_the_way.with_name("01 Be My Husband.1.flac")
    held = Held(monkeypatch, "copied")
    stopped = start_and_hold(areas, held, PASTEL_BLUES)
    copied = suffixed.is_file()

    with areas.client() as client:
        interrupted = interrupted_album(client)
    held.release()
    _ = settle(stopped)

    assert copied
    assert interrupted.cleanup == "done"
    assert not suffixed.exists()
    assert in_the_way.read_bytes() == b"someone else's"
    # The second track was not copied; its folder holds a file, so is reported.
    assert interrupted.leftover_folders == ["Nina Simone/Pastel Blues"]


def test_an_import_that_saves_every_album_leaves_no_record_or_backup(areas: Areas) -> None:
    config_before = sorted(path.name for path in areas.config.iterdir())

    status = import_as_is(areas.client(), ".")

    assert status.status == "finished"
    assert sorted(path.name for path in areas.config.iterdir()) == config_before


def test_a_record_written_before_albums_could_be_replaced_is_cleaned_up(areas: Areas) -> None:
    """An upgrade can find a record an earlier version wrote, without ``replaced``."""
    record = {"folders": [PASTEL_BLUES], "album_id": None, "album_artist": None, "album": None}
    (areas.config / RECORD_NAME).write_text(json.dumps({**record, "copies": []}), encoding="utf-8")

    with areas.client() as client:
        interrupted = interrupted_album(client)

    assert interrupted.cleanup == "done"
    assert interrupted.replaced == []
    assert not (areas.config / RECORD_NAME).exists()
