"""A Beets metadata source for tests: it offers the releases in
``tests.seed.RELEASES``, and never touches the network.

``tests/conftest.py`` makes Beets load it in place of ``musicbrainz``, by
adding this folder to Beets' ``pluginpath``. Beets loads it as the plugin
``fakesource``, through the same loader as ``musicbrainz``. The production
image contains ``backend/src`` alone, so it cannot load it.

It also refuses to write tags into a file in :data:`FULL_DISK_RELEASE`'s
folder, through Beets' ``write`` event, as a full disk would.

Allowed to import Beets, like the builders (see test_beets_boundary.py).
"""

import errno
import os
from pathlib import Path
from typing import Unpack, override
lazy from collections.abc import Iterable, Sequence

from beets.autotag import AlbumInfo, TrackInfo
from beets.library import WriteError
from beets.metadata_plugins import MetadataSourcePlugin
from beets.plugins import BeetsPlugin
lazy from beets.events import WriteEventArgs
lazy from beets.library import Item

from tests.seed import FULL_DISK_RELEASE, RELEASES, UNREACHABLE_ARTIST, Release


class FakeSourcePlugin(MetadataSourcePlugin):
    """Data source ``FakeSource``. Offers every release by the artist Beets
    searches for, whatever the album. Fails for :data:`UNREACHABLE_ARTIST`.
    """

    @override
    def candidates(
        self, items: Sequence[Item], artist: str, album: str, va_likely: bool
    ) -> Iterable[AlbumInfo]:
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
        return next((_album_info(release) for release in RELEASES if release.id == album_id), None)

    @override
    def track_for_id(self, track_id: str) -> TrackInfo | None:
        return None


def _refuse_full_disk(**event: Unpack[WriteEventArgs]) -> None:
    """Beets' ``write`` event, sent before it writes tags into a file."""
    if Path(os.fsdecode(event["path"])).parent.name == FULL_DISK_RELEASE.album:
        raise WriteError(event["path"], OSError(errno.ENOSPC, os.strerror(errno.ENOSPC)))


# As in beets_ui.library.album_task: no function type-checks against
# ``register_listener``'s overloads in Beets 2.15.
BeetsPlugin.listeners["write"].append(_refuse_full_disk)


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
