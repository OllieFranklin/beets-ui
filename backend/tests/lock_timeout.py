"""How long the library's connections wait for another connection's lock in
tests: Beets' ``timeout`` setting, which beets-ui's connections use too
(``lock_timeout`` in ``beets_ui.library.config``).

Tests keep the app's 5 s, Beets' default. A test that holds a lock to make
the app fail would wait that out, so it waits only :data:`SHORT` instead
(the ``short_lock_waits`` fixture in ``conftest.py``).

Allowed to import Beets, like the builders (see test_beets_boundary.py).
"""

from contextlib import contextmanager
lazy from collections.abc import Generator

import beets

SHORT = 0.1
"""Seconds a test that holds a lock waits for it."""


@contextmanager
def waiting_for_locks(seconds: float) -> Generator[None]:
    """Make connections opened inside the block wait ``seconds`` for a lock."""
    before = beets.config["timeout"].as_number()
    beets.config.set({"timeout": seconds})
    try:
        yield
    finally:
        beets.config.set({"timeout": before})
