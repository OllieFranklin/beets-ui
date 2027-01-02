"""Data areas, API helpers and fault injection shared by the import tests."""

import hashlib
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NamedTuple
lazy import sqlite3
lazy from collections.abc import Mapping, Sequence

from fastapi.testclient import TestClient
from pydantic import TypeAdapter
lazy import pytest
lazy from httpx2 import Response

from beets_ui.app import create_app
from beets_ui.library import saving
from beets_ui.library.sqlite import read_only_connection
from beets_ui.locations import Locations
from beets_ui.models.imports import ImportReviewing, ImportStatus, ImportWaiting
from beets_ui.models.inbox import Inbox
from beets_ui.models.interrupted import ImportInterrupted, InterruptedAlbum
from beets_ui.models.left_out import LeftOutFile
from tests.inbox_builder import InboxFile, build_inbox
from tests.library_builder import TrackSpec, build_library
from tests.releases import SHORT_RELEASE
from tests.seed import INBOX_FILES
lazy from beets_ui.models.imports import AlbumQuestion

type _MaybeStatus = ImportStatus | None
_Status = TypeAdapter[_MaybeStatus](_MaybeStatus)

LIBRARY_TRACKS = [TrackSpec(title="Hey Jude", artist="The Beatles", album="Single", length=431.0)]

LIBRARY_AS_READ = [("Hey Jude", "The Beatles", "Single")]
"""The library's tracks, as :func:`tracks` reads them."""


@dataclass(frozen=True)
class Areas:
    config: Path
    music: Path
    inbox: Path

    @property
    def library(self) -> Path:
        return self.config / "library.db"

    def client(self) -> TestClient:
        locations = Locations(config_dir=self.config, music_dir=self.music, inbox_dir=self.inbox)
        return TestClient(create_app(static_dir=None, locations=locations))


def make_areas(tmp_path: Path) -> Areas:
    """A library with one track, an empty music area, and the demo inbox."""
    areas = Areas(config=tmp_path / "config", music=tmp_path / "music", inbox=tmp_path / "inbox")
    for folder in (areas.config, areas.music, areas.inbox):
        folder.mkdir()
    build_library(areas.library, LIBRARY_TRACKS)
    build_inbox(areas.inbox, INBOX_FILES)
    return areas


def files(root: Path) -> dict[str, str]:
    """Every file and folder under ``root``, with a hash of each file's contents."""
    return {
        path.relative_to(root).as_posix(): (
            hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "folder"
        )
        for path in root.rglob("*")
    }


def status_of(response: Response) -> ImportStatus | None:
    return _Status.validate_json(response.content)


def current(client: TestClient) -> ImportStatus | None:
    return status_of(client.get("/api/import"))


def settle(client: TestClient) -> ImportStatus:
    """The import's status once it no longer runs: it waits for an answer,
    or has ended.
    """
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        status = current(client)
        assert status is not None
        if status.status != "running":
            return status
        time.sleep(0.01)
    msg = "The import neither waited nor ended within 30 s"
    raise AssertionError(msg)


def answer(client: TestClient, body: Mapping[str, object]) -> Response:
    return client.post("/api/import/answer", json=body)


def answer_settled(client: TestClient, body: Mapping[str, object]) -> ImportStatus:
    """Answer, check the answer was accepted, and settle."""
    response = answer(client, body)
    assert response.status_code == 202, response.text
    return settle(client)


def keep_reviewed(client: TestClient, status: ImportStatus) -> ImportStatus:
    """Keep the album under review, if one is, and settle."""
    if status.status != "reviewing":
        return status
    return answer_settled(client, {"action": "keep", "album": status.review.album})


def answer_kept(client: TestClient, body: Mapping[str, object]) -> ImportStatus:
    """Answer, settle, and keep the album if it waits in its review."""
    return keep_reviewed(client, answer_settled(client, body))


def finish_as_is(client: TestClient) -> ImportStatus:
    """Answer each album with its own tags, and keep it in its review, until
    the import ends.
    """
    status = settle(client)
    while status.status == "waiting":
        status = answer_kept(
            client, {"action": "as_is", "album": status.question.album, "revision": 1}
        )
    return status


def albums_in(client: TestClient, folder: str) -> list[str]:
    """The albums the listing gives in ``folder`` and below it, as an import names them."""
    response = client.get("/api/inbox")
    assert response.status_code == 200, response.text
    starts = [album.folders[0] for album in Inbox.model_validate_json(response.content).albums]
    return [
        start
        for start in starts
        if folder == "." or start == folder or start.startswith(f"{folder}/")
    ]


def start_import(client: TestClient, folder: str) -> None:
    """Start importing every album in ``folder`` and below it."""
    response = client.post("/api/import", json={"albums": albums_in(client, folder)})
    assert response.status_code == 202, response.text


def import_as_is(client: TestClient, folder: str) -> ImportStatus:
    """Import every album in ``folder``, answering each with its own tags, as
    the first import (without lookups) did.
    """
    start_import(client, folder)
    return finish_as_is(client)


def tracks(client: TestClient) -> list[tuple[str, str, str]]:
    response = client.get("/api/tracks")
    assert response.status_code == 200, response.text
    found = TypeAdapter(list[dict[str, str | int | float | None]]).validate_json(response.content)
    return [(str(t["title"]), str(t["artist"]), str(t["album"])) for t in found]


def link_dir(link: Path, target: Path) -> None:
    """A link to a folder. On Windows a junction: symlinks need a privilege there."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


PASTEL_BLUES_AS_READ = [
    ("Be My Husband", "Nina Simone", "Pastel Blues"),
    ("Nobody Knows You When You're Down and Out", "Nina Simone", "Pastel Blues"),
]
"""Pastel Blues' tracks with its files' own tags, as ``tracks`` reads them."""


PASTEL_BLUES_COPIES = [
    "Nina Simone/Pastel Blues/01 Be My Husband.flac",
    "Nina Simone/Pastel Blues/02 Nobody Knows You When You're Down and Out.mp3",
]


class Held:
    """Holds an import's thread in :class:`SavingRecorder`: just after Beets
    reports the first copy, or just before the record is deleted. A second
    app started on the same areas then sees what a restart at that point
    would leave. Released, the held import fails, as one stopped would.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch, at: Literal["copied", "finished"]) -> None:
        self.reached: threading.Event = threading.Event()
        self._release: threading.Event = threading.Event()
        copied = saving.SavingRecorder.copied

        def held_copied(recorder: saving.SavingRecorder, source: bytes, destination: bytes) -> None:
            copied(recorder, source, destination)
            self._hold()

        def held_finished(_recorder: saving.SavingRecorder) -> None:
            self._hold()

        if at == "copied":
            monkeypatch.setattr(saving.SavingRecorder, "copied", held_copied)
        else:
            monkeypatch.setattr(saving.SavingRecorder, "finished", held_finished)

    def _hold(self) -> None:
        self.reached.set()
        _ = self._release.wait(30)
        msg = "stopped"
        raise RuntimeError(msg)

    def release(self) -> None:
        self._release.set()


def start_and_hold(
    areas: Areas, held: Held, folder: str, duplicate_action: str | None = None
) -> TestClient:
    """Import ``folder``, answer its first album with its own tags (and
    ``duplicate_action``, if given), and return once ``held`` holds the import.
    """
    client = areas.client()
    start_import(client, folder)
    # The album waits for an answer before it saves.
    waiting = settle(client)
    assert waiting.status == "waiting", waiting
    body: dict[str, str | int] = {
        "action": "as_is",
        "album": waiting.question.album,
        "revision": waiting.question.revision,
    }
    if duplicate_action is not None:
        body["duplicate_action"] = duplicate_action
    accepted = answer(client, body)
    assert accepted.status_code == 202, accepted.text
    assert held.reached.wait(30), "The import did not reach the point to hold it at"
    return client


def cleanup_backups(areas: Areas) -> list[Path]:
    return sorted(areas.config.glob("library.db.*.before-import-cleanup*.bak"))


def album_count(database: Path) -> int:
    with read_only_connection(database) as conn:
        [(count,)] = TypeAdapter(list[tuple[int]]).validate_python(
            conn.execute("SELECT count(*) FROM albums").fetchall()
        )
        return count


def interrupted_album(client: TestClient) -> InterruptedAlbum:
    status = current(client)
    assert isinstance(status, ImportInterrupted), status
    return status.interrupted


def albums_folder(areas: Areas, name: str, albums: Sequence[str]) -> str:
    """A folder in the inbox holding copies of the demo inbox's ``albums``, in
    that order (Beets' order is by name). Returns its name.
    """
    build_inbox(
        areas.inbox / name,
        [file for file in INBOX_FILES if file.path.split("/")[0] in albums],
    )
    return name


def start_waiting(client: TestClient, folder: str) -> ImportWaiting:
    """Start importing ``folder``, and return its status once the first album waits."""
    start_import(client, folder)
    return _waiting(client)


def _waiting(client: TestClient) -> ImportWaiting:
    status = settle(client)
    assert isinstance(status, ImportWaiting), status
    return status


def music_files(areas: Areas) -> list[Path]:
    return sorted(path for path in areas.music.rglob("*") if path.is_file())


class Asked(NamedTuple):
    """What a question asks about, without its options."""

    album: int
    folders: list[str]
    left_out: list[LeftOutFile]
    lookup_error: str | None


def asked(question: AlbumQuestion) -> Asked:
    return Asked(question.album, question.folders, question.left_out, question.lookup_error)


class Offered(NamedTuple):
    """What tells a question's candidates apart. Their detail is tested in
    test_api_import_match_detail.py.
    """

    artist: str | None
    album: str | None
    year: int | None
    track_count: int
    match: float
    data_source: str | None
    label: str | None


def offered(question: AlbumQuestion) -> list[Offered]:
    return [
        Offered(c.artist, c.album, c.year, c.track_count, c.match, c.data_source, c.label)
        for c in question.candidates
    ]


def reviewing(client: TestClient, body: dict[str, str | int]) -> ImportReviewing:
    """Answer, and return the import once the album waits in its review."""
    status = answer_settled(client, body)
    assert isinstance(status, ImportReviewing), status
    return status


def add_as_is_for_review(client: TestClient, folder: str) -> ImportReviewing:
    """Import ``folder``, and add its first album with its files' own tags."""
    waiting = start_waiting(client, folder)
    return reviewing(client, {"action": "as_is", "album": waiting.question.album, "revision": 1})


TRIO = "Trio"
"""A folder of three tracks, built by :func:`build_trio`."""
TRIO_THIRD = LeftOutFile(path=f"{TRIO}/03 Three.mp3", reason="no_track_in_release")
"""Trio's third track, which its release has no track for."""


def build_trio(inbox: Path) -> None:
    """Three tracks in ``inbox``/Trio tagged as the two-track short release,
    so the third has no track in it.
    """
    build_inbox(
        inbox / TRIO,
        [
            InboxFile(
                f"0{number} {title}.mp3",
                "mp3",
                title=title,
                artist=SHORT_RELEASE.artist,
                album=SHORT_RELEASE.album,
                track=number,
            )
            for number, title in enumerate(("One", "Two", "Three"), start=1)
        ],
    )


type Stored = str | int | float | None


def track_rows(areas: Areas, *columns: str) -> list[tuple[Stored, ...]]:
    """``columns`` of the imported tracks' rows, in the order they were added:
    all but the library's own track.
    """
    with read_only_connection(areas.library) as conn:
        rows = [
            [row[column] for column in columns]
            for row in _named(conn.execute("SELECT * FROM items WHERE id > 1 ORDER BY id"))
        ]
    return TypeAdapter(list[tuple[Stored, ...]]).validate_python(rows)


def row_paths(areas: Areas) -> list[str]:
    """Each imported track's file, relative to the music area, as its row names it."""
    with read_only_connection(areas.library) as conn:
        rows = _named(conn.execute("SELECT * FROM items WHERE id > 1 ORDER BY id"))
    paths = TypeAdapter(list[bytes]).validate_python([row["path"] for row in rows])
    return [Path(os.fsdecode(path)).as_posix() for path in paths]


def _named(cursor: sqlite3.Cursor) -> list[dict[str, object]]:
    names = [column[0] for column in cursor.description]
    return [
        dict(zip(names, row, strict=True))
        for row in TypeAdapter(list[tuple[object, ...]]).validate_python(cursor.fetchall())
    ]
