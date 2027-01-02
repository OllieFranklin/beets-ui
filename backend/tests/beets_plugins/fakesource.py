"""A Beets metadata source for tests: it offers the releases in
``tests.releases.RELEASES``, and never touches the network.

``tests/conftest.py`` makes Beets load it in place of ``musicbrainz``, by
adding this folder to Beets' ``pluginpath``. Beets loads it as the plugin
``fakesource``, through the same loader as ``musicbrainz``. The production
image contains ``backend/src`` alone, so it cannot load it.

Release IDs are read as ``fake-…``, bare or at the end of a link to
``fake.invalid/release/``, through Beets' own ID extraction, with a pattern
added for this source.

It also refuses to write tags into a file in :data:`FULL_DISK_RELEASE`'s
folder, or one a test names (:data:`tests.fake_source.full_when_written`),
through Beets' ``write`` event, as a full disk would.

Allowed to import Beets, like the builders (see test_beets_boundary.py).
"""

import errno
import os
import re
from pathlib import Path
from typing import Unpack, override
lazy from collections.abc import Iterable, Sequence

from beets.autotag import AlbumInfo, TrackInfo
from beets.library import WriteError
from beets.metadata_plugins import MetadataSourcePlugin
from beets.plugins import BeetsPlugin
from beets.util.id_extractors import PATTERN_BY_SOURCE, extract_release_id
lazy from beets.events import AfterWriteEventArgs, WriteEventArgs
lazy from beets.library import Item

from tests.fake_source import (
    fail_once_moved,
    full_when_written,
    searched,
    searches_open,
    spoil_when_written,
)
from tests.releases import (
    FULL_DISK_RELEASE,
    RELEASES,
    UNREACHABLE_ARTIST,
    UNREACHABLE_RELEASE_ID,
    Release,
)

# Beets reads an ID only by the patterns of the sources it knows. Without one,
# any text would be read as an ID of this source.
PATTERN_BY_SOURCE["fakesource"] = re.compile(r"(?:^|fake\.invalid/release/)(fake-[a-z-]+)$")


class FakeSourcePlugin(MetadataSourcePlugin):
    """Data source ``FakeSource``. Offers every release by the artist Beets
    searches for, whatever the album, and a release by its ID. Fails for
    :data:`UNREACHABLE_ARTIST` and :data:`UNREACHABLE_RELEASE_ID`. A search
    waits while a test holds it (:data:`tests.fake_source.searches_open`), and
    is recorded (:data:`tests.fake_source.searched`).
    """

    @override
    def candidates(
        self, items: Sequence[Item], artist: str, album: str, va_likely: bool
    ) -> Iterable[AlbumInfo]:
        _ = searches_open.wait(30)
        searched.append(artist)
        if artist == UNREACHABLE_ARTIST:
            msg = "The fake source cannot be reached for this artist"
            raise ConnectionError(msg)
        return [
            _album_info(release)
            for release in RELEASES
            if release.artist.casefold() == artist.casefold()
        ]

    @override
    def item_candidates(self, item: Item, artist: str, title: str) -> Iterable[TrackInfo]:
        return []

    @override
    def album_for_id(self, album_id: str) -> AlbumInfo | None:
        # As the musicbrainz plugin does, the ID may be given as a link.
        release_id = extract_release_id(self.data_source, album_id)
        if release_id == UNREACHABLE_RELEASE_ID:
            msg = "The fake source cannot be reached for this release"
            raise ConnectionError(msg)
        return next((_album_info(r) for r in RELEASES if r.id == release_id), None)

    @override
    def track_for_id(self, track_id: str) -> TrackInfo | None:
        return None


def _refuse_full_disk(**event: Unpack[WriteEventArgs]) -> None:
    """Beets' ``write`` event, sent before it writes tags into a file."""
    path = Path(os.fsdecode(event["path"]))
    if path.parent.name == FULL_DISK_RELEASE.album or path.name in full_when_written:
        raise WriteError(event["path"], OSError(errno.ENOSPC, os.strerror(errno.ENOSPC)))


def _spoil_when_written(**event: Unpack[AfterWriteEventArgs]) -> None:
    """Beets' ``after_write`` event, sent once it has written tags into a file."""
    for spoiled in spoil_when_written.get(Path(os.fsdecode(event["path"])).name, []):
        _ = spoiled.write_bytes(b"Spoiled by a test")


def _fail_once_moved(destination: bytes, **_event: object) -> None:
    """Beets' ``item_moved`` event, sent once it has moved a track's file."""
    if Path(os.fsdecode(destination)).name in fail_once_moved:
        raise OSError(errno.EIO, os.strerror(errno.EIO))


# As in beets_ui.library.album_task: no function type-checks against
# ``register_listener``'s overloads in Beets 2.15.
BeetsPlugin.listeners["write"].append(_refuse_full_disk)
BeetsPlugin.listeners["after_write"].append(_spoil_when_written)
BeetsPlugin.listeners["item_moved"].append(_fail_once_moved)


def _album_info(release: Release) -> AlbumInfo:
    tracks = [
        TrackInfo(
            title=title,
            track_id=f"{release.id}-{index}",
            index=index,
            medium=1,
            medium_index=index,
            medium_total=len(release.tracks),
        )
        for index, title in enumerate(release.tracks, start=1)
    ]
    return AlbumInfo(
        tracks,
        album_id=release.id,
        album=release.album,
        artist=release.artist,
        year=release.year,
        label=release.label,
        mediums=1,
        data_source="FakeSource",
    )
