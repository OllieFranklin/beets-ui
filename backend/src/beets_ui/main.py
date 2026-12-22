"""ASGI application entry point."""

import logging
import os
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Literal
lazy from collections.abc import AsyncGenerator
lazy from pathlib import Path

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from beets_ui.library import (
    InvalidTrackError,
    LibraryBackupError,
    LibraryError,
    LibraryMigrationError,
    LibraryMigrationUnsupportedError,
    LibraryNewerThanBeetsError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
    Track,
    migrate_library,
    open_library,
)
from beets_ui.locations import (
    CONFIG_DIR_VARIABLE,
    LIBRARY_DATABASE,
    Locations,
    path_from_environment,
)

APP_VERSION = version("beets-ui")

logger = logging.getLogger(__name__)

UnavailableReason = Literal[
    "config_dir_not_configured",
    "config_dir_not_found",
    "library_not_found",
    "library_schema_mismatch",
    "library_newer_than_beets",
    "library_migration_unsupported",
    "library_backup_failed",
    "library_migration_failed",
    "library_unreadable",
]

type StartupFailure = LibraryMigrationUnsupportedError | LibraryBackupError | LibraryMigrationError


class Health(BaseModel):
    status: Literal["ok"]
    version: str


class LibraryUnavailable(BaseModel):
    """The library cannot be opened. Nothing about its contents is known.

    Messages never include a host path; it is logged on the server.
    """

    error: UnavailableReason
    message: str


class InvalidLibraryData(BaseModel):
    """An item is not a valid track. No tracks are returned.

    ``item_id`` is null when the id itself is invalid, and ``field`` is null
    when the error is not about one field.
    """

    error: Literal["invalid_library_data"]
    message: str
    item_id: int | None
    field: str | None


def _unavailable(error: UnavailableReason, message: str) -> JSONResponse:
    body = LibraryUnavailable(error=error, message=message)
    return JSONResponse(body.model_dump(), status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


def create_app(static_dir: Path | None, locations: Locations) -> FastAPI:
    """Build the application.

    When ``static_dir`` is given (production), the built frontend is served
    from the same origin as the API. ``locations`` are the data areas; library
    endpoints report an area that is not configured or does not exist.

    Starting the app (its lifespan) migrates the library first, if it needs
    it: see :func:`migrate_on_startup`. A backup or migration failure is then
    reported by library endpoints until the app is restarted.
    """
    startup_failure: StartupFailure | None = None

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        nonlocal startup_failure
        startup_failure = migrate_on_startup(locations)
        yield

    app = FastAPI(title="beets-ui", version=APP_VERSION, lifespan=lifespan)

    @app.get("/api/health")
    def health() -> Health:
        return Health(status="ok", version=APP_VERSION)

    @app.get(
        "/api/tracks",
        response_model=list[Track],
        responses={
            status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": InvalidLibraryData},
            status.HTTP_503_SERVICE_UNAVAILABLE: {"model": LibraryUnavailable},
        },
    )
    def tracks() -> list[Track] | JSONResponse:
        if startup_failure is not None:
            return _library_error_response(startup_failure)
        config_dir = locations.config_dir
        if config_dir is None:
            return _unavailable(
                "config_dir_not_configured",
                f"No config directory is configured: set {CONFIG_DIR_VARIABLE}.",
            )
        # Checked here so that a mistyped path is reported as such, and never
        # mistaken for an empty library. Nothing is created.
        if not _is_accessible_dir(config_dir):
            logger.warning("GET /api/tracks: no config directory at %s", config_dir)
            return _unavailable(
                "config_dir_not_found",
                "The config directory does not exist or is not an accessible directory.",
            )
        try:
            with open_library(config_dir / LIBRARY_DATABASE) as library:
                return library.tracks()
        except LibraryError as error:
            # The full message, including the path, stays in the server log.
            logger.warning("GET /api/tracks: %s", error)
            return _library_error_response(error)

    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")

    return app


def migrate_on_startup(locations: Locations) -> StartupFailure | None:
    """Migrate the library in the config area if the pinned Beets would change it.

    The only place an existing library is migrated. Returns a backup or
    migration failure, for library endpoints to report. Every other problem
    (no config area or library, a library a newer Beets wrote, an unreadable
    one) is left for library endpoints to find when they read it.
    """
    config_dir = locations.config_dir
    if config_dir is None or not _is_accessible_dir(config_dir):
        return None
    try:
        migrated = migrate_library(config_dir / LIBRARY_DATABASE)
    except (
        LibraryMigrationUnsupportedError,
        LibraryBackupError,
        LibraryMigrationError,
    ) as error:
        logger.exception("Startup: the library was not migrated")
        return error
    except LibraryError as error:
        logger.warning("Startup: the library was not migrated: %s", error)
        return None
    except Exception:
        # A safety net: an unexpected error must not stop the app from
        # starting (and so from serving /api/health). Nothing was changed:
        # migrate_library reports every failure after its backup itself.
        # Reading the library then reports whatever is wrong with it.
        logger.exception("Startup: checking the library failed unexpectedly")
        return None
    if migrated is not None:
        logger.warning(
            "Startup: migrated the library (%s). It was backed up first to %s",
            "; ".join(migrated.changes),
            migrated.backup,
        )
        for warning in migrated.warnings:
            logger.warning("Startup: %s", warning)
    return None


def _is_accessible_dir(path: Path) -> bool:
    """Whether ``path`` is a directory this process can open and list.

    Opening it, rather than ``Path.is_dir()``, also catches a directory that
    exists but cannot be read, such as a host folder mounted without
    permissions for the container's user. Otherwise the database inside it
    would look missing.
    """
    try:
        with os.scandir(path):
            return True
    except OSError:
        return False


def _library_error_response(error: LibraryError) -> JSONResponse:
    """The response for an adapter error, without the library's path."""
    match error:
        case LibraryNotFoundError():
            return _unavailable(
                "library_not_found",
                f"The config directory has no library database ({LIBRARY_DATABASE}).",
            )
        case LibraryNewerThanBeetsError():
            return _unavailable(
                "library_newer_than_beets",
                "A newer Beets version wrote the library, so it is neither read nor migrated: "
                + "; ".join(error.differences),
            )
        case LibrarySchemaMismatchError():
            return _unavailable(
                "library_schema_mismatch",
                "The library cannot be opened without Beets changing it: "
                + "; ".join(error.differences),
            )
        case LibraryMigrationUnsupportedError():
            return _unavailable(
                "library_migration_unsupported",
                "The library needs a migration that beets-ui cannot run yet, so it was not "
                + "changed: "
                + "; ".join(error.reasons),
            )
        case LibraryBackupError():
            return _unavailable(
                "library_backup_failed",
                "The library needs migrating but could not be backed up, so it was not "
                + f"changed: {error.reason}",
            )
        case LibraryMigrationError():
            return _unavailable(
                "library_migration_failed",
                f"Migrating the library failed: {error.reason}. The backup taken before "
                + f"migrating is in the config directory: {error.backup.name}",
            )
        case LibraryUnreadableError():
            return _unavailable(
                "library_unreadable", f"The library could not be read: {error.reason}"
            )
        case InvalidTrackError():
            body = InvalidLibraryData(
                error="invalid_library_data",
                message=str(error),
                item_id=error.item_id,
                field=error.field,
            )
            return JSONResponse(
                body.model_dump(), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        case _:
            raise error


app = create_app(
    static_dir=path_from_environment(os.environ, "BEETS_UI_STATIC_DIR"),
    locations=Locations.from_environment(os.environ),
)
