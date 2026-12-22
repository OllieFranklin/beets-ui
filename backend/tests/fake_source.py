"""Makes Beets look albums up in the fake metadata source
(``tests/beets_plugins/fakesource.py``) instead of on MusicBrainz.

Allowed to import Beets, like the builders (see test_beets_boundary.py).
"""

from pathlib import Path

import beets

FAKE_SOURCE_DIR = Path(__file__).with_name("beets_plugins")


def use_fake_source() -> None:
    """Name the fake source in place of ``musicbrainz``, after beets-ui has
    configured Beets and before an import first loads plugins.

    Beets loads plugins once per process, from the configured names, the
    first time an import starts (``load_plugins`` in
    ``beets_ui.library.config``). Its ``pluginpath`` adds this folder to the
    ones Beets loads plugins from, so the fake goes through the same loader as
    ``musicbrainz``.
    """
    beets.config.set({"plugins": ["fakesource"], "pluginpath": [str(FAKE_SOURCE_DIR)]})
