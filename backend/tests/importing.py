"""Data areas and API helpers shared by the import tests."""

import hashlib
import time
from dataclasses import dataclass
lazy from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import TypeAdapter
lazy from httpx2 import Response

from beets_ui.locations import Locations
from beets_ui.main import create_app
from beets_ui.models.imports import ImportStatus
from tests.inbox_builder import build_inbox
from tests.library_builder import TrackSpec, build_library
from tests.seed import INBOX_FILES

type _MaybeStatus = ImportStatus | None
_Status = TypeAdapter[_MaybeStatus](_MaybeStatus)

LIBRARY_TRACKS = [TrackSpec(title="Hey Jude", artist="The Beatles", album="Single", length=431.0)]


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


def answer(client: TestClient, body: dict[str, str | int]) -> Response:
    return client.post("/api/import/answer", json=body)


def answer_settled(client: TestClient, body: dict[str, str | int]) -> ImportStatus:
    """Answer, check the answer was accepted, and settle."""
    response = answer(client, body)
    assert response.status_code == 202, response.text
    return settle(client)


def finish_as_is(client: TestClient) -> ImportStatus:
    """Answer each album with its own tags until the import ends."""
    status = settle(client)
    while status.status == "waiting":
        status = answer_settled(client, {"action": "as_is", "album": status.question.album})
    return status


def import_as_is(client: TestClient, folder: str) -> ImportStatus:
    """Import ``folder``, answering each album with its own tags, as the
    first import (without lookups) did.
    """
    response = client.post("/api/import", json={"folder": folder})
    assert response.status_code == 202, response.text
    return finish_as_is(client)


def tracks(client: TestClient) -> list[tuple[str, str, str]]:
    response = client.get("/api/tracks")
    assert response.status_code == 200, response.text
    found = TypeAdapter(list[dict[str, str | int | float | None]]).validate_json(response.content)
    return [(str(t["title"]), str(t["artist"]), str(t["album"])) for t in found]
