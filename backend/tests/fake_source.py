"""Makes Beets look albums up in the fake metadata source
(``tests/beets_plugins/fakesource.py``) instead of on MusicBrainz.

Allowed to import Beets, like the builders (see test_beets_boundary.py).
"""

import threading
from pathlib import Path

import beets

FAKE_SOURCE_DIR = Path(__file__).with_name("beets_plugins")

searches_open = threading.Event()
"""Each search of the fake source waits, for up to 30 s, until this is set. A
test clears it to hold a search while it runs.
"""
searches_open.set()

searched: list[str] = []
"""The artist of each search of the fake source, in order, in this process. A
test clears it to see which albums are looked up from then on.
"""

spoil_when_written: dict[str, list[Path]] = {}
"""File names, each with files to spoil, so they can no longer be read as
audio, once Beets has written its tags into a file of that name. A test adds
to it to make a library copy, or the original it came from, unreadable by
the time the album is reviewed, and clears it after.
"""

full_when_written: set[str] = set()
"""File names whose tags can't be written, as when the disk is full. A test
adds to it, and clears it after.
"""

fail_once_moved: set[str] = set()
"""File names a plugin fails for just after Beets has moved a file to one, and
before Beets stores where it is. A test adds to it, and clears it after.
"""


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
