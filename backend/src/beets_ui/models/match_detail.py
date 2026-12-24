"""What an option in an album's question would change: its penalties, the
album's tags and each file's track. Part of the question in ``imports.py``.

Worked out by ``library/match_detail.py`` without writing anything. A value
Beets stores as empty (an empty string, or 0 for a number) is null here.
"""

from typing import Literal

from pydantic import Field

from beets_ui.models.base import StrictModel

type AlbumTag = Literal[
    "albumartist", "album", "year", "label", "country", "media", "albumdisambig", "catalognum"
]
"""The album's tags a question compares, by their Beets names."""


class TextChange(StrictModel):
    """A value before (from the files) and after (as the option would store it)."""

    before: str | None
    after: str | None
    changed: bool


class NumberChange(StrictModel):
    """A number before (from the files) and after (as the option would store it)."""

    before: int | None
    after: int | None
    changed: bool


class AlbumTagChange(TextChange):
    """One of the album's tags. A number, such as the year, is given as text."""

    tag: AlbumTag


class FileChange(StrictModel):
    """A file of the album, and the track it becomes."""

    path: str = Field(description="Relative to the inbox, with forward slashes.")
    disc: NumberChange
    track: NumberChange
    title: TextChange
    artist: TextChange = Field(description="The track's artist.")
    length: float = Field(description="The file's length, in seconds.")
    track_length: float | None = Field(
        description="The release's track's length, in seconds, if the release gives one."
    )


class ReleaseTrack(StrictModel):
    """A track of the release that no file matches."""

    disc: int | None
    track: int | None
    title: str | None
    length: float | None = Field(description="In seconds, if the release gives one.")


class MatchDetail(StrictModel):
    """What adding the album with this option would store. Nothing is written
    to work it out.
    """

    album_tags: list[AlbumTagChange]
    files: list[FileChange] = Field(
        description="The files that are imported, in the order of the tracks they become."
    )
    tracks_without_file: list[ReleaseTrack] = Field(
        description="The release's tracks that no file matches. Always empty for own tags."
    )
    files_without_track: list[str] = Field(
        description=(
            "Files the release has no track for, relative to the inbox, with forward "
            "slashes. They are not imported. Always empty for own tags."
        )
    )


class Penalty(StrictModel):
    """Part of why a candidate's match is below 100%."""

    name: str = Field(
        description=(
            "Beets' name for it, such as album, tracks or missing_tracks. A plugin "
            "can add names of its own."
        )
    )
    value: float = Field(
        ge=0,
        le=100,
        description=("Percentage points it takes off the match, rounded to one decimal place."),
    )
