"""ASGI application entry point."""

import os
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from beets_ui.library import (
    InvalidTrackError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    Track,
    open_library,
)

APP_VERSION = version("beets-ui")


class Health(BaseModel):
    status: Literal["ok"]
    version: str


class LibraryUnavailable(BaseModel):
    """The library cannot be opened. Nothing about its contents is known."""

    error: Literal["library_not_configured", "library_not_found", "library_schema_mismatch"]
    message: str


class InvalidLibraryData(BaseModel):
    """A stored item is not a valid track. No tracks are returned."""

    error: Literal["invalid_library_data"]
    message: str
    item_id: int
    field: str


def _unavailable(
    error: Literal["library_not_configured", "library_not_found", "library_schema_mismatch"],
    message: str,
) -> JSONResponse:
    body = LibraryUnavailable(error=error, message=message)
    return JSONResponse(body.model_dump(), status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


def create_app(static_dir: Path | None, library_path: Path | None) -> FastAPI:
    """Build the application.

    When ``static_dir`` is given (production), the built frontend is served
    from the same origin as the API. ``library_path`` is the Beets library
    database; without it, library endpoints report that none is configured.
    """
    app = FastAPI(title="beets-ui", version=APP_VERSION)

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
        if library_path is None:
            return _unavailable(
                "library_not_configured", "No library is configured: set BEETS_UI_LIBRARY."
            )
        try:
            with open_library(library_path) as library:
                return library.tracks()
        except LibraryNotFoundError as error:
            return _unavailable("library_not_found", str(error))
        except LibrarySchemaMismatchError as error:
            return _unavailable("library_schema_mismatch", str(error))
        except InvalidTrackError as error:
            body = InvalidLibraryData(
                error="invalid_library_data",
                message=str(error),
                item_id=error.item_id,
                field=error.field,
            )
            return JSONResponse(
                body.model_dump(), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")

    return app


def _path_from_env(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value) if value else None


app = create_app(
    static_dir=_path_from_env("BEETS_UI_STATIC_DIR"),
    library_path=_path_from_env("BEETS_UI_LIBRARY"),
)
