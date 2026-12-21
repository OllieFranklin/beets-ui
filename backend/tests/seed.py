"""The demo library that development and end-to-end stacks start with.

Usage (in the ``backend-dev`` image, see ``compose.yaml``):
    python -m tests.seed [--replace] <config dir>

Without ``--replace``, a config area that already has a library keeps it.
With it, the library is replaced by a fresh copy of the demo library.

This lives under ``tests/`` because only the development and end-to-end
stacks may seed: the production image contains ``backend/src`` alone, so it
cannot. ``e2e/tests/library.spec.ts`` checks the same tracks through the API.
See engineering/architecture.md#seeded-libraries.
"""

import sys
import tempfile
from pathlib import Path

from beets_ui.locations import LIBRARY_DATABASE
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


def main() -> int:
    match sys.argv[1:]:
        case [config_dir]:
            replace = False
        case ["--replace", config_dir]:
            replace = True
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
