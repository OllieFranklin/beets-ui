"""Reading the data areas from the environment."""

from pathlib import Path

from beets_ui.locations import Locations


def test_each_area_is_read_from_its_own_variable() -> None:
    locations = Locations.from_environment(
        {
            "BEETS_UI_CONFIG_DIR": "/config",
            "BEETS_UI_MUSIC_DIR": "/music",
            "BEETS_UI_INBOX_DIR": "/inbox",
        }
    )

    assert locations == Locations(
        config_dir=Path("/config"), music_dir=Path("/music"), inbox_dir=Path("/inbox")
    )


def test_unset_or_empty_variables_leave_the_area_unconfigured() -> None:
    locations = Locations.from_environment({"BEETS_UI_CONFIG_DIR": "", "BEETS_UI_MUSIC_DIR": ""})

    assert locations == Locations(config_dir=None, music_dir=None, inbox_dir=None)
