"""The adapter ignores any Beets configuration in the environment.

Beets reads its configuration lazily and globally, so each case runs in a
fresh interpreter whose environment is set before anything is imported.
"""

import json
import os
import subprocess
import sys
lazy from pathlib import Path

import pytest

from tests.library_builder import TrackSpec, build_library

READ_TRACKS = """
import json, sys
from pathlib import Path
from beets_ui.library import open_library
with open_library(Path(sys.argv[1])) as library:
    print(json.dumps([track.model_dump() for track in library.tracks()]))
"""

# Positive control: Beets on its own does read the configuration planted below.
BEETS_READS_CONFIG = """
import beets
beets.config["timeout"].get()
"""

# Unparseable, so any attempt to read it fails loudly. The settings would also
# change behaviour if it were parsed.
MALFORMED_CONFIG = "library: elsewhere.db\nplugins: [web, fetchart\ntimeout: [\n"


def _run(script: str, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", script, *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _environment(tmp_path: Path, *, beetsdir: Path | None) -> dict[str, str]:
    """An environment whose home and config directories hold a malformed config."""
    home = tmp_path / "home"
    for config_dir in (
        home / ".config" / "beets",  # Linux and macOS default
        home / "AppData" / "Roaming" / "beets",  # Windows default
        home / "xdg" / "beets",
    ):
        config_dir.mkdir(parents=True)
        (config_dir / "config.yaml").write_text(MALFORMED_CONFIG, encoding="utf-8")
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"BEETSDIR", "HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"}
    }
    env |= {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "XDG_CONFIG_HOME": str(home / "xdg"),
    }
    if beetsdir is not None:
        env["BEETSDIR"] = str(beetsdir)
    return env


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "library.db"
    build_library(path, [TrackSpec(title="Jóga", artist="Björk", length=305.0)])
    return path


EXPECTED = [{"id": 1, "title": "Jóga", "artist": "Björk", "album": None, "length": 305.0}]


def test_config_in_beetsdir_has_no_effect(tmp_path: Path, database: Path) -> None:
    beetsdir = tmp_path / "beetsdir"
    beetsdir.mkdir()
    (beetsdir / "config.yaml").write_text(MALFORMED_CONFIG, encoding="utf-8")
    env = _environment(tmp_path, beetsdir=beetsdir)

    control = _run(BEETS_READS_CONFIG, env=env)
    result = _run(READ_TRACKS, str(database), env=env)

    assert control.returncode != 0, "Beets did not read the planted config"
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == EXPECTED


def test_config_in_the_home_directory_has_no_effect(tmp_path: Path, database: Path) -> None:
    env = _environment(tmp_path, beetsdir=None)

    control = _run(BEETS_READS_CONFIG, env=env)
    result = _run(READ_TRACKS, str(database), env=env)

    assert control.returncode != 0, "Beets did not read the planted config"
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == EXPECTED


def test_a_missing_beetsdir_is_not_created(tmp_path: Path, database: Path) -> None:
    beetsdir = tmp_path / "beetsdir"

    result = _run(READ_TRACKS, str(database), env=_environment(tmp_path, beetsdir=beetsdir))

    assert result.returncode == 0, result.stderr
    assert not beetsdir.exists()
