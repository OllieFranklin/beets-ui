"""The releases the fake metadata source offers (``tests/beets_plugins/fakesource.py``),
and what fails in it. Most match an album of the demo inbox (``tests/seed.py``).

Never seen by the development or end-to-end stacks, which look albums up on
MusicBrainz.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Release:
    """A release the fake metadata source offers to tests."""

    id: str
    artist: str
    album: str
    year: int
    label: str
    tracks: tuple[str, ...]


PASTEL_BLUES_RELEASE = Release(
    id="fake-pastel-blues",
    artist="Nina Simone",
    album="Pastel Blues",
    year=1965,
    label="Philips",
    # The release spells the apostrophe as MusicBrainz does, unlike the file.
    tracks=("Be My Husband", "Nobody Knows You When You\u2019re Down and Out"),
)
"""A close match for the Pastel Blues files."""

PASTEL_BLUES_EXPANDED_RELEASE = Release(
    id="fake-pastel-blues-expanded",
    artist="Nina Simone",
    album="Pastel Blues",
    year=2006,
    label="Verve",
    tracks=("Be My Husband", "Nobody Knows You When You\u2019re Down and Out", "Sinnerman"),
)
"""The Pastel Blues files' release with a track that has no file."""

LITTLE_GIRL_BLUE_RELEASE = Release(
    id="fake-little-girl-blue",
    artist="Nina Simone",
    album="Little Girl Blue",
    year=1959,
    label="Bethlehem",
    tracks=("Mood Indigo", "Central Park Blues"),
)
"""A poor match for the Pastel Blues files: the same artist, another album."""

AGAETIS_BYRJUN_RELEASE = Release(
    id="fake-agaetis-byrjun",
    artist="Sigur Rós",
    album="Ágætis byrjun",
    year=1999,
    label="Smekkleysa",
    tracks=("Svefn-g-englar", "Starálfur"),
)
"""A close match for the Ágætis byrjun files."""

SHORT_RELEASE = Release(
    id="fake-two-of-three",
    artist="The Trio",
    album="Two of Three",
    year=2001,
    label="Fake",
    tracks=("One", "Two"),
)
"""A release with fewer tracks than its album's folder has files. No demo
inbox album is by its artist: a test builds one."""

FULL_DISK_RELEASE = Release(
    id="fake-full-disk",
    artist="The Full Disk",
    album="No Room",
    year=2010,
    label="Fake",
    tracks=("Song",),
)
"""Writing tags into a file in this album's folder in the music area fails in
the fake metadata source, as when the disk is full. No demo inbox album is by
its artist: a test builds one."""

UNREACHABLE_ARTIST = "Unreachable"
"""Looking up an album by this artist fails in the fake metadata source, as
when MusicBrainz cannot be reached."""

UNREACHABLE_RELEASE_ID = "fake-unreachable"
"""Looking up this release ID fails in the fake metadata source, as when
MusicBrainz cannot be reached."""

RELEASES = (
    PASTEL_BLUES_RELEASE,
    PASTEL_BLUES_EXPANDED_RELEASE,
    LITTLE_GIRL_BLUE_RELEASE,
    AGAETIS_BYRJUN_RELEASE,
    SHORT_RELEASE,
    FULL_DISK_RELEASE,
)
"""Every release the fake metadata source knows. It offers those by the
artist Beets searches for, so the other inbox albums have no candidates.
"""
