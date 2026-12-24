from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import BaseModel

from beets_ui.app import APP_VERSION, create_app
from beets_ui.locations import Locations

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


class _OpenApi(BaseModel):
    paths: dict[str, object]


# Every path the API has a route for, from the app's own OpenAPI document
# (none takes a path parameter).
_API_ROUTES = frozenset(
    _OpenApi.model_validate(create_app(static_dir=None, locations=NO_LOCATIONS).openapi()).paths
)
_unknown_api_path = (
    st.lists(_segment, min_size=1, max_size=4)
    .map(lambda segments: "/api/" + "/".join(segments))
    .filter(lambda path: path not in _API_ROUTES)
)


_page_path = (
    st.lists(_segment, min_size=1, max_size=4)
    .filter(lambda segments: segments[0] != "api")
    .map(lambda segments: "/" + "/".join(segments))
)


# What a browser sends when it loads or reloads a page.
_PAGE_LOAD = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


@pytest.fixture(scope="module")
def frontend_client() -> TestClient:
    """One app for every example of a property test: building one per example
    is slow enough to break Hypothesis's deadline. Requests don't change it."""
    return TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))


# No deadline: each example looks the path up in the file system, which takes
# about 400 ms on Windows for a reserved device name (COM1, AUX, also with an
# extension), against Hypothesis's 200 ms. The shrinker finds one whenever a
# busy machine makes any example slow.
@settings(deadline=None)
@given(path=_page_path)
def test_page_loads_outside_api_serve_the_frontend(frontend_client: TestClient, path: str) -> None:
    """The frontend's router owns every other path, so loading or reloading one works."""
    response = frontend_client.get(path, headers=_PAGE_LOAD)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "beets-ui test fixture" in response.text


def test_files_are_served_as_themselves() -> None:
    client = TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))

    response = client.get("/assets/app.js")

    assert response.status_code == 200
    assert response.text == 'console.log("fixture");\n'


@pytest.mark.parametrize(
    ("path", "accept"),
    [
        ("/assets/index-OLD.js", "*/*"),
        ("/assets/index-OLD.css", "text/css,*/*;q=0.1"),
        ("/favicon.ico", "image/avif,image/webp,image/*,*/*;q=0.8"),
    ],
)
def test_a_missing_file_is_a_404_not_the_frontend(path: str, accept: str) -> None:
    """A script from an older build must fail as missing, not as HTML in place of a module."""
    client = TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))

    response = client.get(path, headers={"Accept": accept})

    assert response.status_code == 404
    assert not response.headers["content-type"].startswith("text/html")


@pytest.mark.parametrize("path", ["/api", "/api/"])
def test_the_api_root_is_a_json_404(path: str) -> None:
    client = TestClient(create_app(static_dir=STATIC_FIXTURE, locations=NO_LOCATIONS))

    response = client.get(path, headers=_PAGE_LOAD)

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"


@given(path=_unknown_api_path)
def test_unknown_api_paths_are_json_404s_not_frontend_html(
    frontend_client: TestClient, path: str
) -> None:
    """Serving the frontend at "/" must never mask a missing API route as a page."""
    response = frontend_client.get(path, headers=_PAGE_LOAD)

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"
