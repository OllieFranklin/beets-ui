"""ASGI application entry point: the app, configured from the environment.

A MusicBrainz server URL that is not valid stops the app here, at startup,
with a message naming its variable.
"""

import os

from beets_ui.app import create_app
from beets_ui.library import MusicBrainzServer, configure
from beets_ui.locations import Locations, path_from_environment

configure(musicbrainz=MusicBrainzServer.from_environment(os.environ))

app = create_app(
    static_dir=path_from_environment(os.environ, "BEETS_UI_STATIC_DIR"),
    locations=Locations.from_environment(os.environ),
)
