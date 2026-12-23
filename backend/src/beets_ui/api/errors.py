"""The exception handlers that turn errors into the API's error responses.

Routes raise; they do not build error responses. Each error carries its
error code and a message that names no host path (``library/errors.py``,
``areas.py``). The handlers give each code its HTTP status, exhaustively:
a code without a status is a type error. Errors about the server's data are
logged with their paths; refusals of a client's request are not.
"""

import logging
from typing import assert_never
lazy from collections.abc import Callable

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
lazy from starlette.requests import Request
lazy from starlette.responses import Response

from beets_ui.areas import AreaProblem, AreaUnavailableError
from beets_ui.library import (
    ImportAnswerRefusedError,
    ImportRefusedError,
    InvalidTrackError,
    LibraryCreationError,
    LibraryCreationRefusedError,
    LibraryError,
)
from beets_ui.models.errors import (
    AnswerRefusal,
    AnswerRefused,
    CreationRefusal,
    ImportRefusal,
    ImportRefused,
    InvalidLibraryData,
    LibraryCreationFailed,
    LibraryCreationRefused,
    LibraryProblem,
    LibraryUnavailable,
)

logger = logging.getLogger(__name__)


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LibraryError, _handler(LibraryError, _library, log=True))
    app.add_exception_handler(InvalidTrackError, _handler(InvalidTrackError, _invalid, log=True))
    app.add_exception_handler(AreaUnavailableError, _handler(AreaUnavailableError, _area, log=True))
    app.add_exception_handler(ImportRefusedError, _handler(ImportRefusedError, _refused, log=False))
    app.add_exception_handler(
        ImportAnswerRefusedError, _handler(ImportAnswerRefusedError, _answer_refused, log=False)
    )
    # The areas' contents, not the client's request, refuse a new library.
    app.add_exception_handler(
        LibraryCreationRefusedError,
        _handler(LibraryCreationRefusedError, _creation_refused, log=True),
    )
    app.add_exception_handler(
        LibraryCreationError, _handler(LibraryCreationError, _creation_failed, log=True)
    )


def _handler[E: Exception](
    kind: type[E], respond: Callable[[E], JSONResponse], *, log: bool
) -> Callable[[Request, Exception], Response]:
    def handle(request: Request, error: Exception) -> Response:
        # Starlette calls it only for ``kind``, but types it for any exception.
        if not isinstance(error, kind):
            raise error
        if log:
            logger.warning("%s %s: %s", request.method, request.url.path, error)
        return respond(error)

    return handle


def _library(error: LibraryError) -> JSONResponse:
    body = LibraryUnavailable(error=error.code, message=error.message)
    return JSONResponse(body.model_dump(), status_code=_library_status(error.code))


def _library_status(code: LibraryProblem) -> int:
    match code:
        case (
            "library_not_found"
            | "library_schema_mismatch"
            | "library_newer_than_beets"
            | "library_migration_unsupported"
            | "library_backup_failed"
            | "library_migration_failed"
            | "library_unreadable"
        ):
            return status.HTTP_503_SERVICE_UNAVAILABLE
        case _:
            assert_never(code)


def _invalid(error: InvalidTrackError) -> JSONResponse:
    body = InvalidLibraryData(
        error="invalid_library_data",
        message=error.message,
        item_id=error.item_id,
        field=error.field,
    )
    return JSONResponse(body.model_dump(), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


def _area(error: AreaUnavailableError) -> JSONResponse:
    # ``ImportUnavailable``, ``InboxUnavailable`` or ``LibraryCreationUnavailable``, by the route:
    # the same shape, each declaring the codes its route can return.
    body = {"error": error.code, "message": error.message}
    return JSONResponse(body, status_code=_area_status(error.code))


def _area_status(code: AreaProblem) -> int:
    match code:
        case (
            "config_dir_not_configured"
            | "config_dir_not_found"
            | "config_dir_not_writable"
            | "music_dir_not_configured"
            | "music_dir_not_found"
            | "music_dir_not_writable"
            | "inbox_dir_not_configured"
            | "inbox_dir_not_found"
            | "library_not_writable"
        ):
            return status.HTTP_503_SERVICE_UNAVAILABLE
        case _:
            assert_never(code)


def _refused(error: ImportRefusedError) -> JSONResponse:
    body = ImportRefused(error=error.code, message=error.message)
    return JSONResponse(body.model_dump(), status_code=_import_refusal_status(error.code))


def _import_refusal_status(code: ImportRefusal) -> int:
    match code:
        case "invalid_folder":
            return status.HTTP_400_BAD_REQUEST
        case "folder_not_found":
            return status.HTTP_404_NOT_FOUND
        case "import_running" | "cleanup_pending":
            return status.HTTP_409_CONFLICT
        case _:
            assert_never(code)


def _answer_refused(error: ImportAnswerRefusedError) -> JSONResponse:
    body = AnswerRefused(error=error.code, message=error.message)
    return JSONResponse(body.model_dump(), status_code=_answer_refusal_status(error.code))


def _answer_refusal_status(code: AnswerRefusal) -> int:
    match code:
        case "candidate_not_found":
            return status.HTTP_404_NOT_FOUND
        case "not_waiting" | "album_not_current":
            return status.HTTP_409_CONFLICT
        case _:
            assert_never(code)


def _creation_refused(error: LibraryCreationRefusedError) -> JSONResponse:
    body = LibraryCreationRefused(error=error.code, message=error.message)
    return JSONResponse(body.model_dump(), status_code=_creation_refusal_status(error.code))


def _creation_refusal_status(code: CreationRefusal) -> int:
    match code:
        case "library_exists" | "music_dir_not_empty":
            return status.HTTP_409_CONFLICT
        case _:
            assert_never(code)


def _creation_failed(error: LibraryCreationError) -> JSONResponse:
    body = LibraryCreationFailed(error="library_creation_failed", message=error.message)
    return JSONResponse(body.model_dump(), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
