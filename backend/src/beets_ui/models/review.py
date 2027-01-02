"""The review of an album an import has just saved: every tag before and
now, which of them can be edited, kept or removed by the answer. Part of the import's status in
``imports.py``.
"""

from typing import Literal

from pydantic import Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.duplicates import DuplicateOutcome

type TagValue = str | int | float | bool | list[str]
"""A tag's value as Beets reads it from a file."""

type TagChange = Literal["unchanged", "changed", "added", "removed"]


class EditableTag(StrictModel):
    """A tag that ``keep`` can edit, whether or not it has a value now."""

    tag: str = Field(description="Beets' name for the tag.")
    level: Literal["album", "track"] = Field(
        description=(
            "album: edited for the whole album, which sets it on every track, even where "
            "they disagree. track: edited on each track."
        )
    )
    kind: Literal["text", "whole_number", "decimal", "yes_no", "list"] = Field(
        description="The value it takes: a string, a number, a boolean, or a list of strings."
    )
    required: bool = Field(description="Whether it must have a value, so it can't be cleared.")
    minimum: float | None = Field(description="A number's smallest value. Null for other kinds.")
    maximum: float | None = Field(description="A number's largest value. Null for other kinds.")


class TagComparison(StrictModel):
    """One tag Beets manages, as read from the inbox original (``before``)
    and from the library copy (``now``).

    A value Beets reads as empty (an empty text, 0, false or no values) is
    null: Beets stores it as no value. A tag empty in both files is not
    listed.

    - ``unchanged``: the same in both.
    - ``changed``: in both, with different values.
    - ``added``: only in the copy.
    - ``removed``: only in the original.
    """

    tag: str = Field(description="Beets' name for the tag, such as albumartist or mb_trackid.")
    before: TagValue | None
    now: TagValue | None
    change: TagChange


class ReviewedTrack(StrictModel):
    """A track of the album under review, and its tags that are not the
    album's (``AlbumReview.tags``).
    """

    original: str = Field(
        description=(
            "Its original in the inbox, relative to it, with forward slashes, as a "
            "LeftOutFile's path."
        )
    )
    path: str = Field(
        description=(
            "Its copy in the music folder, relative to it, with forward slashes, escaped "
            "as the original's path."
        )
    )
    original_error: str | None = Field(
        description=(
            "Why the original could not be read, such as ReadError: no change can then be "
            "worked out, and tags is empty. Null when it was read."
        )
    )
    copy_error: str | None = Field(
        description=(
            "Why the copy could not be read, such as ReadError: no change can then be "
            "worked out, and tags is empty. Null when it was read."
        )
    )
    tags: list[TagComparison] = Field(
        description="By tag name. Empty if either file could not be read."
    )


class AlbumReview(StrictModel):
    """An album just saved, waiting to be kept or removed:
    ``POST /api/import/answer`` with ``keep``, which can edit its tags, or
    ``remove``.

    Its tags are read from the files on disk: each copy in the music folder
    and the original in the inbox it came from. The album's tags are those
    every track agrees on, both before and now, among the tracks whose files
    were both read. A tag the tracks disagree on is listed on each track
    instead. A track either of whose files could not be read lists no tags,
    and is left out of the album's.
    """

    album: int = Field(
        description=(
            "The album's number, as its question had it. An answer names it, so an answer "
            "meant for another album is refused."
        )
    )
    album_id: int = Field(description="Its ID in the library.")
    album_artist: str
    album_title: str
    release_id: str | None = Field(
        description="The MusicBrainz release it was matched to, or null with its own tags."
    )
    track_count: int
    folders: list[str] = Field(
        description="Its folders in the inbox, relative to it, with forward slashes."
    )
    path: str = Field(
        description=(
            "The folder in the music folder that holds its tracks, relative to it, with "
            "forward slashes."
        )
    )
    duplicates: DuplicateOutcome | None = Field(
        description=(
            "What became of the albums already in the library that it duplicated, or null. "
            "An album it replaced is gone already, and removing this one won't bring it back."
        )
    )
    tags: list[TagComparison] = Field(description="The album's tags, by tag name.")
    editable: list[EditableTag] = Field(
        description=(
            "Every tag that can be edited, by tag name, including those with no value. None "
            "can be while any track has a copy_error."
        )
    )
    save_error: str | None = Field(
        description=(
            "Why saving the last keep's edits failed, or null. The album is still in the "
            "library, as it was before them, and waits again."
        )
    )
    tracks: list[ReviewedTrack] = Field(description="In the album's order.")
