"""GET /api/inbox: the inbox area itself, configured or not, present or
not, with a library or without, and empty. What it lists is tested in
test_api_inbox.py.
"""

lazy from pathlib import Path

from fastapi.testclient import TestClient

from beets_ui.app import create_app
from beets_ui.library import list_inbox
from beets_ui.locations import Locations
from beets_ui.models.inbox import Inbox
from tests.importing import Areas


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

    response = areas.client().get("/api/inbox")

    assert response.status_code == 200, response.text
    assert len(Inbox.model_validate_json(response.content).albums) == 11


def test_an_empty_inbox_has_no_albums_or_folders(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()

    assert list_inbox(inbox) == Inbox(albums=[], left_out=[], folders=[])
