"""``/api/library``: create a library on a new install."""

import logging

from fastapi import APIRouter, status

from beets_ui.areas import creation_target
from beets_ui.library import BEETS_VERSION, create_library
from beets_ui.models.errors import (
    LibraryCreationFailed,
    LibraryCreationRefused,
    LibraryCreationUnavailable,
)
from beets_ui.models.library import LibraryCreated
lazy from beets_ui.api.context import AppContext
lazy from beets_ui.models.library import CreateLibraryRequest

logger = logging.getLogger(__name__)


def router(context: AppContext) -> APIRouter:
    routes = APIRouter()

    @routes.post(
        "/api/library",
        status_code=status.HTTP_201_CREATED,
        response_model=LibraryCreated,
        responses={
            status.HTTP_409_CONFLICT: {"model": LibraryCreationRefused},
            status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": LibraryCreationFailed},
            status.HTTP_503_SERVICE_UNAVAILABLE: {"model": LibraryCreationUnavailable},
        },
    )
    def new_library(_request: CreateLibraryRequest) -> LibraryCreated:
        """Create an empty library in the config area, for a new install.

        Refused if a library exists, or if the music area holds any file other
        than hidden ones: then the config area is more likely mounted in the
        wrong place than new, and an empty library there would hide the real
        one. See engineering/data-locations.md.
        """
        target = creation_target(context.locations)
        create_library(target)
        logger.warning("POST /api/library: created a library at %s", target)
        return LibraryCreated(beets_version=BEETS_VERSION)

    return routes
