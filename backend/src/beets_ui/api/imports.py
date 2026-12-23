"""``/api/import``: start an import, follow it, and answer its questions."""

from fastapi import APIRouter, status

from beets_ui.api.errors import error_responses
from beets_ui.models.errors import AnswerRefused, ImportRefused, ImportUnavailable
lazy from beets_ui.api.context import AppContext
lazy from beets_ui.models.import_requests import Answer, ImportRequest
lazy from beets_ui.models.imports import ImportRunning, ImportStatus


def router(context: AppContext) -> APIRouter:
    routes = APIRouter()

    @routes.post(
        "/api/import",
        status_code=status.HTTP_202_ACCEPTED,
        responses=error_responses(ImportRefused, ImportUnavailable),
    )
    def start_import(request: ImportRequest) -> ImportRunning:
        """Start importing a folder of the inbox, as ``beet import`` would.
        Returns at once; ``GET /api/import`` follows it. Each album is looked
        up, and then waits for an answer: ``POST /api/import/answer``.
        """
        return context.importer.start(context.import_areas(), request.folder)

    @routes.get("/api/import")
    def import_status() -> ImportStatus | None:
        """The current or last import, or null if there has been none since the
        app started. After a restart that interrupted an import, the album it
        was saving, cleaned up at startup, until the next import starts.
        """
        return context.importer.status()

    @routes.post(
        "/api/import/answer",
        status_code=status.HTTP_202_ACCEPTED,
        responses=error_responses(AnswerRefused),
    )
    def answer_import(answer: Answer) -> ImportRunning:
        """Answer the album the import waits on. Returns at once, as the import
        goes on; the next album, if any, then waits in turn.
        """
        return context.importer.answer(answer)

    return routes
