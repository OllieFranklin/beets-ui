"""The adapter ignores any Beets configuration in the environment, and the
values beets-ui forces win over its own config file. Only beets-ui's own
MusicBrainz server variable reaches Beets.

Beets reads its configuration lazily and globally, so each case runs in a
fresh interpreter whose environment is set before anything is imported.
"""

import json
import os
import subprocess
import sys
lazy from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.fake_source import FAKE_SOURCE_DIR
from tests.inbox_builder import build_inbox
from tests.library_builder import TrackSpec, build_library
from tests.seed import DUMMY, INBOX_FILES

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


# Tests that hold a lock shorten the lock timeout (tests/lock_timeout.py), in
# test process: the app keeps Beets' default.
LOCK_TIMEOUT = """
import beets_ui.library
from beets_ui.library.config import lock_timeout
print(lock_timeout())
"""


def test_the_app_waits_beets_default_5_s_for_a_lock(tmp_path: Path) -> None:
    result = _run(LOCK_TIMEOUT, env=_environment(tmp_path, beetsdir=None))

    assert result.returncode == 0, result.stderr
    assert float(result.stdout) == 5.0


# Importing, with beets-ui's committed config or another file in its place.

# Looks albums up in the fake source, never on MusicBrainz, and answers each
# with its own tags, keeping it in its review.
IMPORT = """
import json, sys, time
from pathlib import Path
from beets_ui.library.config import configure
from beets_ui.locations import Locations
from beets_ui.app import create_app
from fastapi.testclient import TestClient
from tests.fake_source import use_fake_source
config_file, config, music, inbox, folder = sys.argv[1:]
if config_file:
    configure(Path(config_file))
use_fake_source()
client = TestClient(create_app(None, Locations(Path(config), Path(music), Path(inbox))))
assert client.post("/api/import", json={"albums": [folder]}).status_code == 202
while (status := client.get("/api/import").json())["status"] in ("running", "waiting", "reviewing"):
    if status["status"] == "waiting":
        question = status["question"]
        answer = {"action": "as_is", "album": question["album"], "revision": question["revision"]}
        client.post("/api/import/answer", json=answer)
    if status["status"] == "reviewing":
        keep = {"action": "keep", "album": status["review"]["album"]}
        client.post("/api/import/answer", json=keep)
    time.sleep(0.01)
print(json.dumps(status))
"""

# Loads the plugins an import would. Loading them looks nothing up.
LOAD_PLUGINS = """
import json, sys
from pathlib import Path
import beets, beets.plugins
from beets_ui.library.config import configure, load_plugins
if sys.argv[1:]:
    configure(Path(sys.argv[1]))
load_plugins()
print(json.dumps({
    "plugins": sorted(plugin.name for plugin in beets.plugins.find_plugins()),
    "musicbrainz_genres": beets.config["musicbrainz"]["genres"].get(bool),
}))
"""


def _areas(tmp_path: Path) -> tuple[Path, Path, Path]:
    config, music, inbox = (tmp_path / name for name in ("config", "music", "inbox"))
    for folder in (config, music, inbox):
        folder.mkdir()
    build_library(config / "library.db", [])
    build_inbox(inbox, INBOX_FILES)
    return config, music, inbox


def _import(
    tmp_path: Path, *, config_file: Path | None, env: dict[str, str]
) -> tuple[dict[str, object], Path, dict[str, bytes]]:
    """Import DUMMY in a fresh interpreter. Returns the import's status, the
    music area, and the inbox's files before the import.
    """
    config, music, inbox = _areas(tmp_path)
    inbox_before = _contents(inbox)
    result = _run(
        IMPORT,
        str(config_file or ""),
        str(config),
        str(music),
        str(inbox),
        DUMMY,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert _contents(inbox) == inbox_before
    return _Json.validate_json(result.stdout), music, inbox_before


def _contents(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


_Json = TypeAdapter(dict[str, object])


def test_forced_values_win_over_the_config_file(tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    config_file = tmp_path / "beets.yaml"
    config_file.write_text(
        f"""
directory: {json.dumps(str(elsewhere / "music"))}
library: {json.dumps(str(elsewhere / "library.db"))}
paths:
  default: from-the-file/$title
import:
  copy: no
  move: yes
  delete: yes
  remux_mp3_in_wav: yes
  resume: ask
  incremental: yes
""",
        encoding="utf-8",
    )

    status, music, inbox_before = _import(tmp_path, config_file=config_file, env=dict(os.environ))

    assert status["status"] == "finished", status
    # Read from the file: it is not forced.
    assert _contents(music) == {
        "from-the-file/Mysterons.flac": inbox_before[f"{DUMMY}/01 Mysterons.flac"]
    }
    assert not elsewhere.exists()


def test_config_in_beetsdir_and_the_home_directory_has_no_effect_on_an_import(
    tmp_path: Path,
) -> None:
    beetsdir = tmp_path / "beetsdir"
    beetsdir.mkdir()
    (beetsdir / "config.yaml").write_text(MALFORMED_CONFIG, encoding="utf-8")
    env = _environment(tmp_path, beetsdir=beetsdir)

    control = _run(BEETS_READS_CONFIG, env=env)
    status, music, inbox_before = _import(tmp_path, config_file=None, env=env)

    assert control.returncode != 0, "Beets did not read the planted config"
    assert status["status"] == "finished", status
    assert _contents(music) == {
        "Portishead/Dummy/01 Mysterons.flac": inbox_before[f"{DUMMY}/01 Mysterons.flac"]
    }
    assert sorted(path.name for path in beetsdir.iterdir()) == ["config.yaml"]


def test_an_import_does_not_create_a_missing_beetsdir(tmp_path: Path) -> None:
    beetsdir = tmp_path / "beetsdir"

    status, _, _ = _import(
        tmp_path, config_file=None, env=_environment(tmp_path, beetsdir=beetsdir)
    )

    assert status["status"] == "finished", status
    assert not beetsdir.exists()


# Plugins.


def test_imports_look_albums_up_on_musicbrainz_with_genres(tmp_path: Path) -> None:
    """The committed config, as the production image has it: musicbrainz,
    and never the fake source tests use.
    """
    result = _run(LOAD_PLUGINS, env=_environment(tmp_path, beetsdir=None))

    assert result.returncode == 0, result.stderr
    assert _Json.validate_json(result.stdout) == {
        "plugins": ["musicbrainz"],
        "musicbrainz_genres": True,
    }


def test_a_plugin_from_outside_beets_ui_cannot_be_loaded(tmp_path: Path) -> None:
    """A config file naming a folder of plugins, such as the fake source's,
    does not get them loaded: the folders plugins load from are forced.
    """
    config_file = tmp_path / "beets.yaml"
    config_file.write_text(
        f"plugins: [fakesource]\npluginpath: [{json.dumps(str(FAKE_SOURCE_DIR))}]\n",
        encoding="utf-8",
    )

    result = _run(LOAD_PLUGINS, str(config_file), env=_environment(tmp_path, beetsdir=None))

    assert result.returncode != 0
    assert "RuntimeError: Beets loaded the plugins [], not the configured ['fakesource']" in (
        result.stderr
    )


# The MusicBrainz server.

# Starts the app as the production image does, then loads the plugins an
# import would, and reports the server Beets' MusicBrainz client calls.
# Building the client looks nothing up.
APP_MUSICBRAINZ = """
import json
import beets, beets.plugins
import beets_ui.main
from beets_ui.library.config import load_plugins
load_plugins()
[plugin] = beets.plugins.find_plugins()
print(json.dumps({
    "api_root": plugin.mb_api.api_root,
    "musicbrainz_genres": beets.config["musicbrainz"]["genres"].get(bool),
}))
"""

# The same, with another config file in place of beets.yaml.
FILE_MUSICBRAINZ = """
import json, os, sys
from pathlib import Path
import beets, beets.plugins
from beets_ui.library.config import MusicBrainzServer, configure, load_plugins
configure(Path(sys.argv[1]), MusicBrainzServer.from_environment(os.environ))
load_plugins()
[plugin] = beets.plugins.find_plugins()
print(json.dumps({
    "api_root": plugin.mb_api.api_root,
    "musicbrainz_genres": beets.config["musicbrainz"]["genres"].get(bool),
}))
"""


def _with_musicbrainz_url(env: dict[str, str], url: str | None) -> dict[str, str]:
    env = {key: value for key, value in env.items() if key != "BEETS_UI_MUSICBRAINZ_URL"}
    return env if url is None else env | {"BEETS_UI_MUSICBRAINZ_URL": url}


@pytest.mark.parametrize("url", [None, ""])
def test_unset_or_empty_the_app_looks_albums_up_on_musicbrainz_org(
    tmp_path: Path, url: str | None
) -> None:
    env = _with_musicbrainz_url(_environment(tmp_path, beetsdir=None), url)

    result = _run(APP_MUSICBRAINZ, env=env)

    assert result.returncode == 0, result.stderr
    assert _Json.validate_json(result.stdout) == {
        "api_root": "https://musicbrainz.org/ws/2",
        "musicbrainz_genres": True,
    }


@pytest.mark.parametrize(
    ("url", "api_root"),
    [
        ("http://e2e-musicbrainz:8080", "http://e2e-musicbrainz:8080/ws/2"),
        ("https://musicbrainz.example.org/", "https://musicbrainz.example.org/ws/2"),
    ],
)
def test_the_app_looks_albums_up_on_the_server_in_its_variable(
    tmp_path: Path, url: str, api_root: str
) -> None:
    """Beets' own config in BEETSDIR and the home directory is still ignored."""
    beetsdir = tmp_path / "beetsdir"
    beetsdir.mkdir()
    (beetsdir / "config.yaml").write_text(MALFORMED_CONFIG, encoding="utf-8")
    env = _with_musicbrainz_url(_environment(tmp_path, beetsdir=beetsdir), url)

    result = _run(APP_MUSICBRAINZ, env=env)

    assert result.returncode == 0, result.stderr
    assert _Json.validate_json(result.stdout) == {
        "api_root": api_root,
        "musicbrainz_genres": True,
    }


def test_the_server_in_the_variable_wins_over_the_config_file(tmp_path: Path) -> None:
    config_file = tmp_path / "beets.yaml"
    config_file.write_text(
        "plugins: [musicbrainz]\n"
        "musicbrainz:\n  host: from-the-file.example.org\n  https: yes\n  genres: yes\n",
        encoding="utf-8",
    )
    env = _environment(tmp_path, beetsdir=None)

    from_file = _run(FILE_MUSICBRAINZ, str(config_file), env=_with_musicbrainz_url(env, None))
    from_variable = _run(
        FILE_MUSICBRAINZ,
        str(config_file),
        env=_with_musicbrainz_url(env, "http://e2e-musicbrainz:8080"),
    )

    assert from_file.returncode == 0, from_file.stderr
    assert _Json.validate_json(from_file.stdout) == {
        "api_root": "https://from-the-file.example.org/ws/2",
        "musicbrainz_genres": True,
    }
    assert from_variable.returncode == 0, from_variable.stderr
    # The file's other MusicBrainz settings still apply.
    assert _Json.validate_json(from_variable.stdout) == {
        "api_root": "http://e2e-musicbrainz:8080/ws/2",
        "musicbrainz_genres": True,
    }


def test_a_malformed_server_url_stops_the_app_naming_the_variable(tmp_path: Path) -> None:
    """Each kind of malformed value is in ``test_musicbrainz_server.py``."""
    env = _with_musicbrainz_url(
        _environment(tmp_path, beetsdir=None), "https://musicbrainz.example.org/ws/2"
    )

    result = _run("import beets_ui.main", env=env)

    assert result.returncode != 0
    assert (
        "beets_ui.library.config.MusicBrainzURLError: BEETS_UI_MUSICBRAINZ_URL must be a "
        "MusicBrainz server's base URL, such as https://musicbrainz.example.org, but it must "
        "not have a path: 'https://musicbrainz.example.org/ws/2'"
    ) in result.stderr
