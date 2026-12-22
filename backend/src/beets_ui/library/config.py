"""beets-ui's Beets configuration.

Beets keeps one global, lazily read configuration (``beets.config``) that
would otherwise come from ``BEETSDIR`` or the user's home directory.
:func:`configure` replaces it with Beets' built-in defaults, then the file
committed with beets-ui (``beets.yaml``), then :data:`FORCED`, so a forced
value always wins over the file. ``beets_db.py`` calls it when it is first
imported, before any Beets code reads the configuration.

The library database and the music folder are never taken from this
configuration: beets-ui passes them to each Beets ``Library`` it opens,
because tests build several apps, with different folders, in one process.
"""

from pathlib import Path
from threading import Lock

import beets
import beets.plugins

CONFIG_FILE = Path(__file__).with_name("beets.yaml")
"""The Beets config committed with beets-ui."""

FORCED: dict[str, object] = {
    # Plugins come from beets-ui's own image, never from other folders.
    "pluginpath": [],
    # A metadata source that fails raises, rather than Beets only logging it,
    # so that the album's question can report it (importer.py).
    "raise_on_error": True,
    # beets-ui takes its own backup before migrating (migration.py).
    "create_backup_before_migrations": False,
    "import": {
        # Copy only: the inbox originals are never moved, linked or deleted.
        "copy": True,
        "move": False,
        "link": False,
        "hardlink": False,
        "reflink": False,
        "delete": False,
        # Beets would write the MP3 stream of such a WAV next to it and
        # delete the WAV. beets-ui leaves the file out instead (importer.py).
        "remux_mp3_in_wav": False,
        # Resuming and incremental imports keep a state file in Beets' own
        # config folder (BEETSDIR or the home directory), which is never used.
        "resume": False,
        "incremental": False,
    },
}
"""Values beets-ui forces, whatever the file says."""


def configure(config_file: Path = CONFIG_FILE) -> None:
    """Replace Beets' global configuration: defaults, then ``config_file``,
    then :data:`FORCED`. Nothing in the environment is read.
    """
    beets.config.clear()
    beets.config.read(user=False, defaults=True)
    beets.config.set_file(str(config_file))
    beets.config.set(FORCED)


_plugins_lock = Lock()


def load_plugins() -> None:
    """Load the plugins the configuration names, if they are not loaded yet.

    Beets keeps loaded plugins globally, for the whole process, and loads
    them only once: a later change to the configuration does not change
    them. Raises :class:`RuntimeError` if a plugin it names could not be
    loaded, which Beets itself would only log.
    """
    with _plugins_lock:
        beets.plugins.load_plugins()
        loaded = sorted(plugin.name for plugin in beets.plugins.find_plugins())
    configured = sorted(beets.config["plugins"].as_str_seq())
    if loaded != configured:
        msg = f"Beets loaded the plugins {loaded}, not the configured {configured}"
        raise RuntimeError(msg)
