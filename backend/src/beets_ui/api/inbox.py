"""``/api/inbox``: the inbox as the albums an import would find."""

from fastapi import APIRouter

from beets_ui.api.errors import error_responses
from beets_ui.areas import inbox_dir
from beets_ui.library import list_inbox
from beets_ui.models.errors import InboxUnavailable
lazy from beets_ui.api.context import AppContext
lazy from beets_ui.models.inbox import Inbox


def router(context: AppContext) -> APIRouter:
    routes = APIRouter()

    @routes.get(
        "/api/inbox",
        responses=error_responses(InboxUnavailable),
    )
    def inbox() -> Inbox:
        """The inbox as an import of all of it would find it: its albums in
        import order, the files each leaves out, and its folders as a tree,
        each saying whether it can be imported. Every file is opened, as the
        import opens it. Needs no library.
        """
        return list_inbox(inbox_dir(context.locations))

    return routes
