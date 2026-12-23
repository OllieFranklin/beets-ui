"""``/api/tracks``: the library's tracks."""

from fastapi import APIRouter, status

from beets_ui.library import open_library
from beets_ui.models.errors import InvalidLibraryData, LibraryUnavailable
lazy from beets_ui.api.context import AppContext
lazy from beets_ui.models.tracks import Track


def router(context: AppContext) -> APIRouter:
    routes = APIRouter()

    @routes.get(
        "/api/tracks",
        responses={
            status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": InvalidLibraryData},
            status.HTTP_503_SERVICE_UNAVAILABLE: {"model": LibraryUnavailable},
        },
    )
    def tracks() -> list[Track]:
        with open_library(context.library_database()) as library:
            return library.tracks()

    return routes
