"""Beets' metadata source in tests, the network guard, the import tests'
data areas, and a short lock timeout for the tests that hold a lock.

Tests never look anything up on MusicBrainz. Before any test runs, this file
names the fake metadata source in place of ``musicbrainz``
(``tests/fake_source.py``). ``test_beets_isolation.py`` checks, in fresh
interpreters, that beets-ui itself loads ``musicbrainz`` and not the fake.

Every test also runs with the network blocked: a connection to anything
other than this machine fails, and fails the test, even if the code that
tried caught the error.
"""

import socket
lazy from collections.abc import Iterator
lazy from pathlib import Path

import pytest

from beets_ui.library.config import configure
from tests.fake_source import use_fake_source
from tests.importing import Areas, make_areas
from tests.lock_timeout import SHORT, waiting_for_locks

# beets-ui's own configuration, as the app has it (importing the adapter
# already applied it), then the fake source in place of musicbrainz.
configure()
use_fake_source()


@pytest.fixture
def areas(tmp_path: Path) -> Areas:
    """A library with one track, an empty music area, and the demo inbox."""
    return make_areas(tmp_path)


@pytest.fixture
def short_lock_waits() -> Iterator[None]:
    """Connections the test opens wait only :data:`tests.lock_timeout.SHORT`
    for another connection's lock, not the app's 5 s, for a test that holds a
    lock to make the app fail.
    """
    with waiting_for_locks(SHORT):
        yield


class NetworkBlockedError(OSError):
    """A test tried to reach another machine."""


_LOOPBACK = frozenset({"localhost", "127.0.0.1", "::1"})

type _AddressInfo = tuple[
    socket.AddressFamily,
    socket.SocketKind,
    int,
    str,
    tuple[str, int] | tuple[str, int, int, int] | tuple[int, bytes],
]


@pytest.fixture(autouse=True)
def block_network() -> Iterator[None]:
    """Fail a test that tries to connect to, or look up, another machine.

    Loopback stays allowed: the event loop of the test client uses a socket
    pair, which on Windows connects over it. Patched with a ``MonkeyPatch``
    of its own, so that a test undoing its own patches keeps the guard.
    """
    attempts: list[str] = []
    connect = socket.socket.connect
    getaddrinfo = socket.getaddrinfo

    def guarded_connect(self: socket.socket, address: tuple[object, ...] | str | bytes) -> None:
        host = address[0] if isinstance(address, tuple) else address
        if host not in _LOOPBACK:
            attempts.append(f"connect to {address!r}")
            msg = f"Tests must not reach the network: connect to {address!r}"
            raise NetworkBlockedError(msg)
        connect(self, address)

    def guarded_getaddrinfo(
        host: bytes | str | None,
        port: bytes | str | int | None,
        family: int = 0,
        kind: int = 0,
        proto: int = 0,
        flags: int = 0,
    ) -> list[_AddressInfo]:
        if host not in _LOOPBACK and host is not None:
            attempts.append(f"look up {host!r}")
            msg = f"Tests must not reach the network: look up {host!r}"
            raise NetworkBlockedError(msg)
        return getaddrinfo(host, port, family, kind, proto, flags)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, "connect", guarded_connect)
        patch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
        yield
    assert attempts == [], f"The test tried to reach the network: {attempts}"
