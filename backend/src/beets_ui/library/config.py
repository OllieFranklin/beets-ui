"""beets-ui's Beets configuration.

Beets keeps one global, lazily read configuration (``beets.config``) that
would otherwise come from ``BEETSDIR`` or the user's home directory.
:func:`configure` replaces it with Beets' built-in defaults, then the file
committed with beets-ui (``beets.yaml``), then :data:`FORCED`, so a forced
value always wins over the file, then the MusicBrainz server, if one is
given. ``beets_db.py`` calls it when it is first imported, before any Beets
code reads the configuration, and ``main.py`` again, with the server from
:data:`MUSICBRAINZ_URL_VARIABLE`, before the app is built.

The library database and the music folder are never taken from this
configuration: beets-ui passes them to each Beets ``Library`` it opens,
because tests build several apps, with different folders, in one process.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Self
from urllib.parse import SplitResult, urlsplit
lazy from collections.abc import Mapping

import beets
import beets.plugins

CONFIG_FILE = Path(__file__).with_name("beets.yaml")
"""The Beets config committed with beets-ui."""

FORCED: dict[str, object] = {
    # Plugins come from beets-ui's own image, never from other folders.
    "pluginpath": [],
    # A metadata source that fails raises, rather than Beets only logging it,
    # so that the album's question can report it (album_task.py).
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
        # delete the WAV. beets-ui leaves the file out instead (inbox.py).
        "remux_mp3_in_wav": False,
        # Resuming and incremental imports keep a state file in Beets' own
        # config folder (BEETSDIR or the home directory), which is never used.
        "resume": False,
        "incremental": False,
    },
}
"""Values beets-ui forces, whatever the file says."""

MUSICBRAINZ_URL_VARIABLE = "BEETS_UI_MUSICBRAINZ_URL"
"""The MusicBrainz server's base URL. Unset or empty: Beets' default,
musicbrainz.org."""


_HOST_NAME = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)*\.?")
"""A host name, or an IPv4 address: dot-separated labels of letters, digits,
hyphens and underscores (Compose service names may hold them). ``urlsplit``
lowercases it, and checks a bracketed IPv6 address itself."""


_BAD_PORT = "its port is not a number from 1 to 65535"


class MusicBrainzURLError(ValueError):
    """The variable holds a value Beets could not build working URLs from."""


@dataclass(frozen=True)
class MusicBrainzServer:
    """A MusicBrainz server other than Beets' default."""

    host: str
    """The host, with its port if the URL gives one, as Beets' ``host``."""
    https: bool

    @classmethod
    def from_url(cls, url: str) -> Self:
        """The server at ``url``, an ``http`` or ``https`` URL with a host
        and nothing after it but an optional ``/``.

        Raises :class:`MusicBrainzURLError`, naming the variable, otherwise.
        """
        try:
            parts = urlsplit(url)
        except ValueError:
            raise _invalid(url, "it is not a URL") from None
        if parts.scheme not in {"http", "https"}:
            raise _invalid(url, "it must start with http:// or https://")
        host = _host(url, parts)
        if parts.username is not None or parts.password is not None:
            raise _invalid(url, "it must not hold credentials")
        if parts.path not in {"", "/"}:
            raise _invalid(url, "it must not have a path")
        if "#" in url:
            raise _invalid(url, "it must not have a fragment")
        if "?" in url:
            raise _invalid(url, "it must not have a query")
        return cls(host=host, https=parts.scheme == "https")

    @classmethod
    def from_environment(cls, environ: Mapping[str, str]) -> Self | None:
        """The server in :data:`MUSICBRAINZ_URL_VARIABLE`, or None (Beets'
        default, musicbrainz.org) if it is unset or empty.
        """
        value = environ.get(MUSICBRAINZ_URL_VARIABLE)
        return cls.from_url(value) if value else None


def _host(url: str, parts: SplitResult) -> str:
    """The URL's host, with its port if it gives one, as Beets' ``host``."""
    try:
        port = parts.port
    except ValueError:
        raise _invalid(url, _BAD_PORT) from None
    if port == 0:
        raise _invalid(url, _BAD_PORT)
    if not parts.hostname:
        raise _invalid(url, "it has no host")
    if ":" in parts.hostname:
        host = f"[{parts.hostname}]"
    elif _HOST_NAME.fullmatch(parts.hostname):
        host = parts.hostname
    else:
        raise _invalid(url, "its host is not a host name or an IP address")
    return host if port is None else f"{host}:{port}"


def _invalid(url: str, reason: str) -> MusicBrainzURLError:
    return MusicBrainzURLError(
        f"{MUSICBRAINZ_URL_VARIABLE} must be a MusicBrainz server's base URL, such as "
        f"https://musicbrainz.example.org, but {reason}: {url!r}"
    )


def configure(
    config_file: Path = CONFIG_FILE, musicbrainz: MusicBrainzServer | None = None
) -> None:
    """Replace Beets' global configuration: defaults, then ``config_file``,
    then :data:`FORCED`, then ``musicbrainz``, the server imports look albums
    up on. With None, the file's server, which is Beets' default
    (musicbrainz.org) unless the file sets one. Nothing in the environment
    is read.
    """
    beets.config.clear()
    beets.config.read(user=False, defaults=True)
    beets.config.set_file(str(config_file))
    beets.config.set(FORCED)
    if musicbrainz is not None:
        beets.config.set({"musicbrainz": {"host": musicbrainz.host, "https": musicbrainz.https}})


def lock_timeout() -> float:
    """How long, in seconds, a connection to a library waits for another
    connection's lock before it fails with "database is locked".

    Beets' own ``timeout`` setting, which beets-ui leaves at Beets' default
    (5 s). Beets passes it to its own connections, and so does beets-ui, to
    the ones it opens itself (``beets_db.py``, ``sqlite.py``).
    """
    return beets.config["timeout"].as_number()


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
