"""The demo library and inbox that development and end-to-end stacks start with.

Usage (in the ``backend-dev`` image, see ``compose.yaml``):
    python -m tests.seed [--replace] <config dir>
    python -m tests.seed --inbox <inbox dir>

Without ``--replace``, a config area that already has a library keeps it.
With it, the library is replaced by a fresh copy of the demo library.
With ``--inbox``, the demo inbox's files are generated in an empty inbox
folder; one that holds anything is kept.

This lives under ``tests/`` because only the development and end-to-end
stacks may seed: the production image contains ``backend/src`` alone, so it
cannot. ``e2e/tests/api/library.spec.ts`` checks the same tracks through the API,
and imports one of the inbox's albums.
See engineering/architecture.md#seeded-libraries.
"""

import sys
import tempfile
import time
from pathlib import Path

from beets_ui.locations import LIBRARY_DATABASE
from tests.inbox_builder import InboxFile, build_inbox
from tests.library_builder import TrackSpec, build_library

DEMO_TRACKS = (
    TrackSpec(title="Airbag", artist="Radiohead", album="OK Computer", length=284.0),
    TrackSpec(title="Paranoid Android", artist="Radiohead", album="OK Computer", length=383.0),
    TrackSpec(title="Jóga", artist="Björk", album="Homogenic", length=305.0),
    TrackSpec(title="Bachelorette", artist="Björk", album="Homogenic", length=312.0),
    TrackSpec(title="Hoppípolla", artist="Sigur Rós", album="Takk...", length=268.0),
    TrackSpec(title="So What", artist="Miles Davis", album="Kind of Blue", length=562.0),
    # A single, so it has no album.
    TrackSpec(title="Hey Jude", artist="The Beatles", length=431.0),
)


PASTEL_BLUES = "Nina Simone - Pastel Blues"
"""An album of FLAC and MP3 files, with cover art beside them."""
WHITE_ALBUM = "The Beatles - The Beatles"
"""A multi-disc album, one folder per disc."""
AGAETIS_BYRJUN = "Sigur Rós - Ágætis byrjun"
"""Non-ASCII names, and a track without a year."""
DUMMY = "Portishead - Dummy"
"""Files Beets would write into the inbox to read: one with no extension,
and a WAV file holding MP3 audio."""
MEZZANINE = "Massive Attack - Mezzanine"
"""A plain album, for the end-to-end tests to import at one screen width."""
LOADED = "The Velvet Underground - Loaded"
"""A plain album, for the end-to-end tests to import twice at one screen
width: the second time, the first is already in the library."""
PAINFUL = "Yo La Tengo - Painful"
"""As ``LOADED``, at the other screen width."""
COLOSSAL_YOUTH = "Young Marble Giants - Colossal Youth"
"""A plain album, for the end-to-end tests to edit the tags of before
importing it, at one screen width."""
SIMPLE_THINGS = "Zero 7 - Simple Things"
"""As ``COLOSSAL_YOUTH``, at the other screen width."""
CONATUS = "Zola Jesus - Conatus"
"""A plain album, for the end-to-end tests to import and remove in its review at
one screen width."""
STRIDULUM = "Zola Jesus - Stridulum"
"""As ``CONATUS``, at the other screen width."""
ARKHON = "Zola Jesus - Arkhon"
OKOVI = "Zola Jesus - Okovi"
"""Plain albums, for the end-to-end tests to import together at one screen width."""
TAIGA = "Zola Jesus - Taiga"
VERSIONS = "Zola Jesus - Versions"
"""As ``ARKHON`` and ``OKOVI``, at the other screen width."""
DEDICATION = "Zomby - Dedication"
"""A plain album, for the end-to-end tests to edit in its review at one screen
width."""
ULTRA = "Zomby - Ultra"
"""As ``DEDICATION``, at the other screen width."""

INBOX_FILES = (
    InboxFile(
        f"{PASTEL_BLUES}/01 Be My Husband.flac",
        "flac",
        title="Be My Husband",
        artist="Nina Simone",
        album="Pastel Blues",
        track=1,
        year=1965,
    ),
    InboxFile(
        f"{PASTEL_BLUES}/02 Nobody Knows You When You're Down and Out.mp3",
        "mp3",
        title="Nobody Knows You When You're Down and Out",
        artist="Nina Simone",
        album="Pastel Blues",
        track=2,
        year=1965,
    ),
    InboxFile(f"{PASTEL_BLUES}/cover.jpg", "not_audio"),
    InboxFile(
        f"{WHITE_ALBUM}/CD1/01 Back in the U.S.S.R..flac",
        "flac",
        title="Back in the U.S.S.R.",
        artist="The Beatles",
        album="The Beatles",
        track=1,
        disc=1,
        year=1968,
    ),
    InboxFile(
        f"{WHITE_ALBUM}/CD1/02 Dear Prudence.flac",
        "flac",
        title="Dear Prudence",
        artist="The Beatles",
        album="The Beatles",
        track=2,
        disc=1,
        year=1968,
    ),
    InboxFile(
        f"{WHITE_ALBUM}/CD2/01 Birthday.mp3",
        "mp3",
        title="Birthday",
        artist="The Beatles",
        album="The Beatles",
        track=1,
        disc=2,
        year=1968,
    ),
    InboxFile(
        f"{AGAETIS_BYRJUN}/01 Svefn-g-englar.flac",
        "flac",
        title="Svefn-g-englar",
        artist="Sigur Rós",
        album="Ágætis byrjun",
        track=1,
        year=1999,
    ),
    InboxFile(
        f"{AGAETIS_BYRJUN}/02 Starálfur.mp3",
        "mp3",
        title="Starálfur",
        artist="Sigur Rós",
        album="Ágætis byrjun",
        track=2,
    ),
    InboxFile(
        f"{DUMMY}/01 Mysterons.flac",
        "flac",
        title="Mysterons",
        artist="Portishead",
        album="Dummy",
        track=1,
        year=1994,
    ),
    InboxFile(
        f"{DUMMY}/02 Sour Times",
        "mp3",
        title="Sour Times",
        artist="Portishead",
        album="Dummy",
        track=2,
        year=1994,
    ),
    InboxFile(
        f"{DUMMY}/03 Strangers.wav",
        "mp3_in_wav",
        title="Strangers",
        artist="Portishead",
        album="Dummy",
        track=3,
        year=1994,
    ),
    InboxFile(
        f"{MEZZANINE}/01 Angel.mp3",
        "mp3",
        title="Angel",
        artist="Massive Attack",
        album="Mezzanine",
        track=1,
        year=1998,
    ),
    InboxFile(
        f"{MEZZANINE}/02 Teardrop.flac",
        "flac",
        title="Teardrop",
        artist="Massive Attack",
        album="Mezzanine",
        track=2,
        year=1998,
    ),
    InboxFile(
        f"{LOADED}/01 Who Loves the Sun.mp3",
        "mp3",
        title="Who Loves the Sun",
        artist="The Velvet Underground",
        album="Loaded",
        track=1,
        year=1970,
    ),
    InboxFile(
        f"{LOADED}/02 Sweet Jane.flac",
        "flac",
        title="Sweet Jane",
        artist="The Velvet Underground",
        album="Loaded",
        track=2,
        year=1970,
    ),
    InboxFile(
        f"{PAINFUL}/01 Big Day Coming.flac",
        "flac",
        title="Big Day Coming",
        artist="Yo La Tengo",
        album="Painful",
        track=1,
        year=1993,
    ),
    InboxFile(
        f"{PAINFUL}/02 From a Motel 6.mp3",
        "mp3",
        title="From a Motel 6",
        artist="Yo La Tengo",
        album="Painful",
        track=2,
        year=1993,
    ),
    InboxFile(
        f"{COLOSSAL_YOUTH}/01 Searching for Mr. Right.flac",
        "flac",
        title="Searching for Mr. Right",
        artist="Young Marble Giants",
        album="Colossal Youth",
        track=1,
        year=1980,
    ),
    InboxFile(
        f"{COLOSSAL_YOUTH}/02 Include Me Out.mp3",
        "mp3",
        title="Include Me Out",
        artist="Young Marble Giants",
        album="Colossal Youth",
        track=2,
        year=1980,
    ),
    InboxFile(
        f"{SIMPLE_THINGS}/01 I Have Seen.flac",
        "flac",
        title="I Have Seen",
        artist="Zero 7",
        album="Simple Things",
        track=1,
        year=2001,
    ),
    InboxFile(
        f"{SIMPLE_THINGS}/02 Polaris.mp3",
        "mp3",
        title="Polaris",
        artist="Zero 7",
        album="Simple Things",
        track=2,
        year=2001,
    ),
    InboxFile(
        f"{CONATUS}/01 Vessel.flac",
        "flac",
        title="Vessel",
        artist="Zola Jesus",
        album="Conatus",
        track=1,
        year=2011,
    ),
    InboxFile(
        f"{CONATUS}/02 Hikikomori.mp3",
        "mp3",
        title="Hikikomori",
        artist="Zola Jesus",
        album="Conatus",
        track=2,
        year=2011,
    ),
    InboxFile(
        f"{STRIDULUM}/01 Night.mp3",
        "mp3",
        title="Night",
        artist="Zola Jesus",
        album="Stridulum",
        track=1,
        year=2010,
    ),
    InboxFile(
        f"{STRIDULUM}/02 Trust Me.flac",
        "flac",
        title="Trust Me",
        artist="Zola Jesus",
        album="Stridulum",
        track=2,
        year=2010,
    ),
    InboxFile(
        f"{ARKHON}/01 Lost.flac",
        "flac",
        title="Lost",
        artist="Zola Jesus",
        album="Arkhon",
        track=1,
        year=2022,
    ),
    InboxFile(
        f"{ARKHON}/02 The Fall.mp3",
        "mp3",
        title="The Fall",
        artist="Zola Jesus",
        album="Arkhon",
        track=2,
        year=2022,
    ),
    InboxFile(
        f"{OKOVI}/01 Doma.flac",
        "flac",
        title="Doma",
        artist="Zola Jesus",
        album="Okovi",
        track=1,
        year=2017,
    ),
    InboxFile(
        f"{OKOVI}/02 Exhumed.mp3",
        "mp3",
        title="Exhumed",
        artist="Zola Jesus",
        album="Okovi",
        track=2,
        year=2017,
    ),
    InboxFile(
        f"{TAIGA}/01 Dangerous Days.flac",
        "flac",
        title="Dangerous Days",
        artist="Zola Jesus",
        album="Taiga",
        track=1,
        year=2014,
    ),
    InboxFile(
        f"{TAIGA}/02 Hunger.mp3",
        "mp3",
        title="Hunger",
        artist="Zola Jesus",
        album="Taiga",
        track=2,
        year=2014,
    ),
    InboxFile(
        f"{VERSIONS}/01 Avalanche.flac",
        "flac",
        title="Avalanche",
        artist="Zola Jesus",
        album="Versions",
        track=1,
        year=2013,
    ),
    InboxFile(
        f"{VERSIONS}/02 Fall Back.mp3",
        "mp3",
        title="Fall Back",
        artist="Zola Jesus",
        album="Versions",
        track=2,
        year=2013,
    ),
    InboxFile(
        f"{DEDICATION}/01 Witch Hunt.mp3",
        "mp3",
        title="Witch Hunt",
        artist="Zomby",
        album="Dedication",
        track=1,
        year=2011,
    ),
    InboxFile(
        f"{DEDICATION}/02 Natalia's Song.flac",
        "flac",
        title="Natalia's Song",
        artist="Zomby",
        album="Dedication",
        track=2,
        year=2011,
    ),
    InboxFile(
        f"{ULTRA}/01 Reflection.flac",
        "flac",
        title="Reflection",
        artist="Zomby",
        album="Ultra",
        track=1,
        year=2016,
    ),
    InboxFile(
        f"{ULTRA}/02 Burst.mp3",
        "mp3",
        title="Burst",
        artist="Zomby",
        album="Ultra",
        track=2,
        year=2016,
    ),
)
"""The demo inbox: albums of generated audio files, waiting to be imported."""


def seed(config_dir: Path, *, replace: bool) -> bool:
    """Put the demo library in ``config_dir``. Return whether it was written.

    The library is built in a staging directory of its own inside
    ``config_dir``, and then renamed over the final name. An interrupted run never leaves a partial
    library, and concurrent runs never share a staging file or its SQLite
    journal. ``config_dir`` must exist: like the app, seeding never creates
    a config area.
    """
    if not config_dir.is_dir():
        msg = f"{config_dir} is not a directory"
        raise NotADirectoryError(msg)
    database = config_dir / LIBRARY_DATABASE
    if database.exists() and not replace:
        return False
    # A directory, not mkstemp: SQLite then creates the file with the usual
    # permissions, which the app's own user needs to read it, and removing
    # the directory also removes any journal SQLite left in it.
    with tempfile.TemporaryDirectory(prefix=".seeding-", dir=config_dir) as staging_dir:
        staging = Path(staging_dir) / LIBRARY_DATABASE
        build_library(staging, DEMO_TRACKS)
        _replace(staging, database)
    return True


def _replace(staging: Path, database: Path) -> None:
    """Rename ``staging`` over ``database``.

    Windows refuses a rename over a file that a concurrent seed is renaming
    over at the same moment ("access denied"), so that is retried for up to a
    second. A rename on Linux, where seeding runs in containers, never fails
    that way; a real permission error still fails, a second later.
    """
    deadline = time.monotonic() + 1
    while True:
        try:
            staging.replace(database)
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.01)
        else:
            return


def seed_inbox(inbox_dir: Path) -> bool:
    """Generate the demo inbox in ``inbox_dir``. Return whether it was written.

    An inbox that holds anything is kept. ``inbox_dir`` must exist.
    """
    if not inbox_dir.is_dir():
        msg = f"{inbox_dir} is not a directory"
        raise NotADirectoryError(msg)
    if any(inbox_dir.iterdir()):
        return False
    build_inbox(inbox_dir, INBOX_FILES)
    return True


def main() -> int:
    match sys.argv[1:]:
        case [config_dir]:
            replace = False
        case ["--replace", config_dir]:
            replace = True
        case ["--inbox", inbox_dir]:
            if seed_inbox(Path(inbox_dir)):
                sys.stdout.write(f"Generated the demo inbox in {inbox_dir}.\n")
            else:
                sys.stdout.write(f"Kept the existing inbox in {inbox_dir}.\n")
            return 0
        case _:
            sys.stderr.write(__doc__ or "")
            return 2
    if seed(Path(config_dir), replace=replace):
        sys.stdout.write(f"Seeded the demo library in {config_dir}.\n")
    else:
        sys.stdout.write(f"Kept the existing library in {config_dir}.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
