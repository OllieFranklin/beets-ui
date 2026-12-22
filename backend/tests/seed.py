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
        staging.replace(database)
    return True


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
