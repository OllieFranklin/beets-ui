"""``/api/tracks``: the library's tracks."""

from fastapi import APIRouter

from beets_ui.api.errors import error_responses
from beets_ui.library import open_library
from beets_ui.models.errors import InvalidLibraryData, LibraryUnavailable
lazy from beets_ui.api.context import AppContext
lazy from beets_ui.models.tracks import Track


def router(context: AppContext) -> APIRouter:
    routes = APIRouter()

    @routes.get(
        "/api/tracks",
        responses=error_responses(InvalidLibraryData, LibraryUnavailable),
    )
    def tracks() -> list[Track]:
        with open_library(context.library_database()) as library:
            return library.tracks()

    return routes
