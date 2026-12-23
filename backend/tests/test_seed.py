"""The demo library that development and end-to-end stacks are seeded with."""

from concurrent.futures import ThreadPoolExecutor
lazy from pathlib import Path

import pytest

from beets_ui.library import open_library
from tests.library_builder import TrackSpec, build_library
from tests.seed import DEMO_TRACKS, INBOX_FILES, seed, seed_inbox
lazy from beets_ui.models.tracks import Track


def _tracks(config_dir: Path) -> list[Track]:
    with open_library(config_dir / "library.db") as library:
        return library.tracks()


def _as_spec(track: Track) -> TrackSpec:
    return TrackSpec(
        title=track.title or "",
        artist=track.artist or "",
        album=track.album or "",
        length=track.length,
    )


def test_seeds_the_demo_tracks_into_an_empty_config_dir(tmp_path: Path) -> None:
    assert seed(tmp_path, replace=False)

    assert [_as_spec(track) for track in _tracks(tmp_path)] == list(DEMO_TRACKS)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["library.db"]


def test_the_demo_library_has_several_albums_a_non_ascii_title_and_a_missing_field(
    tmp_path: Path,
) -> None:
    seed(tmp_path, replace=False)
    tracks = _tracks(tmp_path)

    assert len({track.album for track in tracks if track.album is not None}) >= 3
    assert any(track.title is not None and not track.title.isascii() for track in tracks)
    assert any(track.album is None for track in tracks)


def test_keeps_an_existing_library(tmp_path: Path) -> None:
    build_library(tmp_path / "library.db", [TrackSpec(title="Mine")])
    before = (tmp_path / "library.db").read_bytes()

    assert not seed(tmp_path, replace=False)

    assert (tmp_path / "library.db").read_bytes() == before


def test_replace_restores_the_demo_library(tmp_path: Path) -> None:
    build_library(tmp_path / "library.db", [TrackSpec(title="Mine")])

    assert seed(tmp_path, replace=True)

    assert [_as_spec(track) for track in _tracks(tmp_path)] == list(DEMO_TRACKS)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["library.db"]


def test_concurrent_seeds_each_leave_the_demo_library(tmp_path: Path) -> None:
    """For example `just reseed` while `just dev` is starting its seed."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = [pool.submit(seed, tmp_path, replace=True) for _ in range(4)]

    assert [run.result() for run in runs] == [True] * 4
    assert [_as_spec(track) for track in _tracks(tmp_path)] == list(DEMO_TRACKS)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["library.db"]


def test_a_missing_config_dir_is_refused_and_not_created(tmp_path: Path) -> None:
    missing = tmp_path / "config"

    with pytest.raises(NotADirectoryError):
        seed(missing, replace=False)

    assert not missing.exists()


# The demo inbox.


def test_generates_the_demo_inbox_in_an_empty_folder(tmp_path: Path) -> None:
    assert seed_inbox(tmp_path)

    assert sorted(
        path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*") if path.is_file()
    ) == sorted(file.path for file in INBOX_FILES)


def test_the_demo_inbox_has_flac_and_mp3_several_discs_non_ascii_and_a_missing_tag() -> None:
    audio = [file for file in INBOX_FILES if file.format in {"flac", "mp3"}]

    assert {file.format for file in audio} == {"flac", "mp3"}
    assert any(file.disc == 2 for file in audio)
    assert any(not file.title.isascii() for file in audio)
    assert any(file.year == 0 for file in audio)


def test_keeps_an_inbox_that_holds_anything(tmp_path: Path) -> None:
    (tmp_path / "mine").mkdir()

    assert not seed_inbox(tmp_path)

    assert [path.name for path in tmp_path.rglob("*")] == ["mine"]
