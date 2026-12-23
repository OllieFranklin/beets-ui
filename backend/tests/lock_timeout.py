"""How long the library's connections wait for another connection's lock in
tests: Beets' ``timeout`` setting, which beets-ui's connections use too
(``lock_timeout`` in ``beets_ui.library.config``).

The app keeps Beets' default of 5 s. Tests that hold a lock to make the app
fail would wait that out, so every test waits only :data:`SHORT` (set in
``conftest.py``). A test that holds a lock the app must outwait waits
:data:`LONG` instead (the ``long_lock_waits`` fixture).

Allowed to import Beets, like the builders (see test_beets_boundary.py).
"""

from contextlib import contextmanager
lazy from collections.abc import Generator

import beets

SHORT = 0.1
"""Seconds every test's connections wait for a lock."""

LONG = 5.0
"""Seconds that outlast anything a test does while it holds a lock."""


def use_short_lock_timeout() -> None:
    """Make the library's connections wait only :data:`SHORT` for a lock,
    after beets-ui has configured Beets.
    """
    beets.config.set({"timeout": SHORT})


@contextmanager
def waiting_for_locks(seconds: float) -> Generator[None]:
    """Make connections opened inside the block wait ``seconds`` for a lock."""
    before = beets.config["timeout"].as_number()
    beets.config.set({"timeout": seconds})
    try:
        yield
    finally:
        beets.config.set({"timeout": before})
