from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from beets_ui.locations import Locations
from beets_ui.main import APP_VERSION, create_app

STATIC_FIXTURE = Path(__file__).parent / "fixtures" / "static"
NO_LOCATIONS = Locations(config_dir=None, music_dir=None, inbox_dir=None)


def test_health_reports_ok_and_version() -> None:
    client = TestClient(create_app(static_dir=None, locations=NO_LOCATIONS))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": APP_VERSION}


def test_serves_frontend_and_api_from_one_origin() -> None:
    client = TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))

    page = client.get("/")
    api = client.get("/api/health")

    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert api.status_code == 200


_segment = st.text(
    alphabet=st.characters(categories=("Ll", "Lu", "Nd"), include_characters="-_"),
    min_size=1,
    max_size=20,
)
_unknown_api_path = (
    st.lists(_segment, min_size=1, max_size=4)
    .map(lambda segments: "/api/" + "/".join(segments))
    .filter(lambda path: path != "/api/health")
)


_page_path = (
    st.lists(_segment, min_size=1, max_size=4)
    .filter(lambda segments: segments[0] != "api")
    .map(lambda segments: "/" + "/".join(segments))
)


@given(path=_page_path)
def test_paths_outside_api_serve_the_frontend(path: str) -> None:
    """The frontend's router owns every other path, so loading or reloading one works."""
    client = TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))

    response = client.get(path)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "beets-ui test fixture" in response.text


def test_files_are_served_as_themselves() -> None:
    client = TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))

    response = client.get("/assets/app.js")

    assert response.status_code == 200
    assert response.text == 'console.log("fixture");\n'


@pytest.mark.parametrize("path", ["/api", "/api/"])
def test_the_api_root_is_a_json_404(path: str) -> None:
    client = TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))

    response = client.get(path)

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"


@given(path=_unknown_api_path)
def test_unknown_api_paths_are_json_404s_not_frontend_html(path: str) -> None:
    """Serving the frontend at "/" must never mask a missing API route as a page."""
    client = TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))

    response = client.get(path)

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"
