"""The exception handlers that turn errors into the API's error responses,
and the error responses each route declares.

Routes raise; they do not build error responses. Each error carries its
error code and a message that names no host path (``library/``,
``areas.py``). :func:`status_of` gives each code its HTTP status,
exhaustively: a code without a status is a type error.

A route declares its error bodies with :func:`error_responses`, which lists
each body under the statuses of the codes it can carry, so ``openapi.json``
follows :func:`status_of`. A handler renders an error with the body its route
declares for that status, so an error a route does not declare fails, rather
than answering outside the contract. Errors about the server's data are
logged with their paths; refusals of a client's request are not.
"""

import logging
from typing import Literal, assert_never, get_args, get_origin
lazy from collections.abc import Callable

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, TypeAdapter
lazy from starlette.requests import Request
lazy from starlette.responses import Response

from beets_ui.areas import AreaUnavailableError
from beets_ui.library import (
    ImportAnswerRefusedError,
    ImportRefusedError,
    InvalidTrackError,
    LibraryCreationError,
    LibraryCreationRefusedError,
    LibraryError,
)
from beets_ui.models.errors import ErrorCode

logger = logging.getLogger(__name__)

type _CodedError = (
    LibraryError
    | AreaUnavailableError
    | ImportRefusedError
    | ImportAnswerRefusedError
    | LibraryCreationRefusedError
)

type _Body = tuple[ErrorCode, dict[str, object]]
"""An error's code, and the fields of its response body."""

_CODES = TypeAdapter(list[ErrorCode])


def status_of(code: ErrorCode) -> int:
    """The HTTP status of an error response with ``code``."""
    match code:
        case (
            "no_albums_chosen"
            | "album_repeated"
            | "album_name_not_usable"
            | "blank_search"
            | "invalid_release_id"
            | "blank_tag"
            | "invalid_number"
            | "tag_not_editable"
            | "invalid_value"
        ):
            return status.HTTP_400_BAD_REQUEST
        case "album_not_in_inbox" | "candidate_not_found" | "track_not_found":
            return status.HTTP_404_NOT_FOUND
        case (
            "import_running"
            | "cleanup_pending"
            | "not_waiting"
            | "album_not_current"
            | "not_reviewing"
            | "review_waiting"
            | "duplicate_action_required"
            | "duplicate_action_not_needed"
            | "revision_not_current"
            | "copy_unreadable"
            | "library_exists"
            | "music_dir_not_empty"
        ):
            return status.HTTP_409_CONFLICT
        case "invalid_library_data" | "library_creation_failed":
            return status.HTTP_500_INTERNAL_SERVER_ERROR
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
            | "library_not_found"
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


def error_responses(*bodies: type[BaseModel]) -> dict[int | str, dict[str, object]]:
    """A route's ``responses``: each of ``bodies`` under the status of each
    code its ``error`` field can carry. Raises :class:`TypeError` if two
    bodies would share a status.
    """
    responses: dict[int | str, dict[str, object]] = {}
    for body in bodies:
        for code in _codes(body):
            declared = responses.setdefault(status_of(code), {"model": body})
            if declared["model"] is not body:
                msg = f"{body.__name__} and another body both have status {status_of(code)}"
                raise TypeError(msg)
    return responses


def _codes(body: type[BaseModel]) -> list[ErrorCode]:
    """The codes ``body``'s ``error`` field can carry."""
    return _CODES.validate_python(_literal_values(body.model_fields["error"].annotation))


def _literal_values(annotation: object) -> list[object]:
    """The values of a ``Literal``, or of a union of them."""
    args: tuple[object, ...] = get_args(annotation)
    if get_origin(annotation) is Literal:
        return list(args)
    return [value for arg in args for value in _literal_values(arg)]


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LibraryError, _handler(LibraryError, _coded, log=True))
    app.add_exception_handler(InvalidTrackError, _handler(InvalidTrackError, _invalid, log=True))
    app.add_exception_handler(
        AreaUnavailableError, _handler(AreaUnavailableError, _coded, log=True)
    )
    app.add_exception_handler(ImportRefusedError, _handler(ImportRefusedError, _coded, log=False))
    app.add_exception_handler(
        ImportAnswerRefusedError, _handler(ImportAnswerRefusedError, _coded, log=False)
    )
    # The areas' contents, not the client's request, refuse a new library.
    app.add_exception_handler(
        LibraryCreationRefusedError, _handler(LibraryCreationRefusedError, _coded, log=True)
    )
    app.add_exception_handler(
        LibraryCreationError, _handler(LibraryCreationError, _creation_failed, log=True)
    )


def _handler[E: Exception](
    kind: type[E], body: Callable[[E], _Body], *, log: bool
) -> Callable[[Request, Exception], Response]:
    def handle(request: Request, error: Exception) -> Response:
        # Starlette calls it only for ``kind``, but types it for any exception.
        if not isinstance(error, kind):
            raise error
        if log:
            logger.warning("%s %s: %s", request.method, request.url.path, error)
        code, fields = body(error)
        status_code = status_of(code)
        model = _declared_body(request, status_code)
        return JSONResponse(model.model_validate(fields).model_dump(), status_code=status_code)

    return handle


def _declared_body(request: Request, status_code: int) -> type[BaseModel]:
    """The body the request's route declares for ``status_code``."""
    route: object = request.scope.get("route")
    if isinstance(route, APIRoute):
        declared = route.responses.get(status_code, {}).get("model")
        if isinstance(declared, type) and issubclass(declared, BaseModel):
            return declared
    msg = f"{request.method} {request.url.path} declares no error body for {status_code}"
    raise TypeError(msg)


def _coded(error: _CodedError) -> _Body:
    return error.code, {"error": error.code, "message": error.message}


def _invalid(error: InvalidTrackError) -> _Body:
    code = "invalid_library_data"
    fields = {"error": code, "message": error.message, "item_id": error.item_id}
    return code, {**fields, "field": error.field}


def _creation_failed(error: LibraryCreationError) -> _Body:
    code = "library_creation_failed"
    return code, {"error": code, "message": error.message}
