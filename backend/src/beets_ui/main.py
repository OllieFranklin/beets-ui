"""ASGI application entry point."""

import os
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

APP_VERSION = version("beets-ui")


class Health(BaseModel):
    status: Literal["ok"]
    version: str


def create_app(static_dir: Path | None) -> FastAPI:
    """Build the application.

    When ``static_dir`` is given (production), the built frontend is served
    from the same origin as the API.
    """
    app = FastAPI(title="beets-ui", version=APP_VERSION)

    @app.get("/api/health")
    def health() -> Health:
        return Health(status="ok", version=APP_VERSION)

    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")

    return app


def _static_dir_from_env() -> Path | None:
    value = os.environ.get("BEETS_UI_STATIC_DIR")
    return Path(value) if value else None


app = create_app(_static_dir_from_env())
