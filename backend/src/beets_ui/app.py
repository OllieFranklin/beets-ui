"""Build the application: its startup and shutdown, routes and error handlers."""

import asyncio
from contextlib import asynccontextmanager
from importlib.metadata import version
lazy from collections.abc import AsyncGenerator
lazy from pathlib import Path

from fastapi import FastAPI

from beets_ui.api import health, imports, inbox, library, tracks
from beets_ui.api.context import AppContext
from beets_ui.api.errors import add_error_handlers
from beets_ui.api.frontend import FrontendFiles
from beets_ui.startup import clean_up_on_startup, migrate_on_startup
lazy from beets_ui.locations import Locations

APP_VERSION = version("beets-ui")

SHUTDOWN_TIMEOUT = 10.0
"""Seconds the app waits, when it shuts down, for an import it has stopped
to end. Less than the 15 s Compose gives the container to stop.
"""


def create_app(static_dir: Path | None, locations: Locations) -> FastAPI:
    """Build the application.

    When ``static_dir`` is given (production), the built frontend is served
    from the same origin as the API. ``locations`` are the data areas; library
    endpoints report an area that is not configured or does not exist.

    Starting the app (its lifespan) migrates the library first, if it needs
    it: see :func:`~beets_ui.startup.migrate_on_startup`. A backup or
    migration failure is then reported by library endpoints until the app is
    restarted. Then it cleans up an album an import left half-imported, if
    there is one, and ``GET /api/import`` reports it: see
    :func:`~beets_ui.startup.clean_up_on_startup`.
    """
    context = AppContext(locations)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        context.startup_failure = migrate_on_startup(locations)
        interrupted = clean_up_on_startup(locations)
        if interrupted is not None:
            context.importer.interrupted(interrupted)
        yield
        # An import waiting for an answer would wait forever. Stopping it lets
        # an album being saved finish, rather than be cut off at exit.
        await asyncio.to_thread(context.importer.shutdown, SHUTDOWN_TIMEOUT)

    app = FastAPI(title="beets-ui", version=APP_VERSION, lifespan=lifespan)
    add_error_handlers(app)
    app.include_router(health.router(APP_VERSION))
    app.include_router(tracks.router(context))
    app.include_router(inbox.router(context))
    app.include_router(imports.router(context))
    app.include_router(library.router(context))
    if static_dir is not None:
        app.mount("/", FrontendFiles(directory=static_dir, html=True), name="frontend")
    return app
