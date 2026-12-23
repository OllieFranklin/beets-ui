"""``/api/health``: whether the app is up, and its version."""

from fastapi import APIRouter

from beets_ui.models.health import Health


def router(version: str) -> APIRouter:
    routes = APIRouter()

    @routes.get("/api/health")
    def health() -> Health:
        return Health(status="ok", version=version)

    return routes
