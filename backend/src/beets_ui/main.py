"""ASGI application entry point: the app, configured from the environment."""

import os

from beets_ui.app import create_app
from beets_ui.locations import Locations, path_from_environment

app = create_app(
    static_dir=path_from_environment(os.environ, "BEETS_UI_STATIC_DIR"),
    locations=Locations.from_environment(os.environ),
)
