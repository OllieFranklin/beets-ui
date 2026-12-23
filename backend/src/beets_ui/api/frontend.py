"""The built frontend, served from the same origin as the API in production."""

from typing import override

from fastapi import status
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.requests import Request
lazy from starlette.responses import Response
lazy from starlette.types import Scope


class FrontendFiles(StaticFiles):
    """The built frontend, served at "/".

    A page load (a request that accepts HTML) for a path that is not a file
    gets ``index.html``, so that the frontend's router shows the page for it,
    also when the page is loaded or reloaded there. Anything else that is
    missing stays a 404: a script or stylesheet from an older build gets a
    404, not HTML the browser would refuse as a module. A path under ``/api``
    never falls back: an unknown API path stays a JSON 404.
    """

    @override
    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            request = Request(scope)
            if (
                error.status_code != status.HTTP_404_NOT_FOUND
                or _is_api_path(request.url.path)
                or "text/html" not in request.headers.get("accept", "")
            ):
                raise
            return await super().get_response("index.html", scope)


def _is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")
