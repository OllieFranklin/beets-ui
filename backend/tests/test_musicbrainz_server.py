"""Reading the MusicBrainz server from the environment.

That the server reaches Beets, and that a bad value stops the app, is
checked in fresh interpreters in ``test_beets_isolation.py``.
"""

import pytest

from beets_ui.library.config import MusicBrainzServer, MusicBrainzURLError


@pytest.mark.parametrize("value", [None, ""])
def test_unset_or_empty_leaves_beets_default(value: str | None) -> None:
    environ = {} if value is None else {"BEETS_UI_MUSICBRAINZ_URL": value}

    assert MusicBrainzServer.from_environment(environ) is None


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://mb.example.org", MusicBrainzServer("mb.example.org", https=True)),
        ("http://e2e-musicbrainz:8080", MusicBrainzServer("e2e-musicbrainz:8080", https=False)),
        ("https://mb.example.org:8443/", MusicBrainzServer("mb.example.org:8443", https=True)),
        ("HTTP://MB.Example.org", MusicBrainzServer("mb.example.org", https=False)),
        ("http://192.168.1.20:5000", MusicBrainzServer("192.168.1.20:5000", https=False)),
        ("http://e2e_musicbrainz.:8080", MusicBrainzServer("e2e_musicbrainz.:8080", https=False)),
        ("http://[::1]:5000/", MusicBrainzServer("[::1]:5000", https=False)),
    ],
)
def test_a_url_gives_beets_host_with_its_port_and_scheme(
    url: str, expected: MusicBrainzServer
) -> None:
    assert MusicBrainzServer.from_environment({"BEETS_UI_MUSICBRAINZ_URL": url}) == expected


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("musicbrainz.example.org", "it must start with http:// or https://"),
        ("ftp://musicbrainz.example.org", "it must start with http:// or https://"),
        ("http:///ws/2", "it has no host"),
        ("https://", "it has no host"),
        ("https://user:secret@musicbrainz.example.org", "it must not hold credentials"),
        ("https://token@musicbrainz.example.org", "it must not hold credentials"),
        ("https://musicbrainz.example.org/ws/2", "it must not have a path"),
        ("https://musicbrainz.example.org//", "it must not have a path"),
        ("https://musicbrainz.example.org/?fmt=json", "it must not have a query"),
        ("https://musicbrainz.example.org?", "it must not have a query"),
        ("https://musicbrainz.example.org/#top", "it must not have a fragment"),
        ("https://musicbrainz.example.org#", "it must not have a fragment"),
        ("http://exa mple.org", "its host is not a host name or an IP address"),
        ("http://musicbrainz..example.org", "its host is not a host name or an IP address"),
        ("http://.example.org", "its host is not a host name or an IP address"),
        ("http://mb.example.org%2f", "its host is not a host name or an IP address"),
        ("http://musicbrainz.example.org:port", "its port is not a number from 1 to 65535"),
        ("http://[::1", "it is not a URL"),
        ("http://musicbrainz.example.org:0", "its port is not a number from 1 to 65535"),
        ("http://musicbrainz.example.org:70000", "its port is not a number from 1 to 65535"),
    ],
)
def test_a_malformed_url_is_refused_naming_the_variable(url: str, reason: str) -> None:
    with pytest.raises(MusicBrainzURLError) as raised:
        MusicBrainzServer.from_environment({"BEETS_UI_MUSICBRAINZ_URL": url})

    assert str(raised.value) == (
        "BEETS_UI_MUSICBRAINZ_URL must be a MusicBrainz server's base URL, such as "
        f"https://musicbrainz.example.org, but {reason}: {url!r}"
    )
