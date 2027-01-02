"""What a client sends to ``/api/import`` (``api/imports.py``): the albums to
import, and the answers to an album's question.
"""

from typing import Annotated, ClassVar, Literal

from pydantic import MISSING, BaseModel, ConfigDict, Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.review import TagValue

type DuplicateChoice = Literal["replace", "keep_both"]
"""What to do with the albums already in the library that the album duplicates."""

_DUPLICATE_ACTION = Field(
    default=None,
    description=(
        "Required when the chosen option has duplicates, and refused when it has none. "
        "replace removes them from the library, and deletes their files and art in "
        "the music area for good; keep_both adds the album beside them. To leave the "
        "album out, answer skip."
    ),
)


class ApplyAnswer(StrictModel):
    """Add the album to the library with a candidate's tags (Beets' ``APPLY``)."""

    action: Literal["apply"]
    album: int
    revision: int = Field(
        description="The question's revision, so that a candidate from an earlier list is refused."
    )
    candidate: int = Field(ge=0, description="The candidate's index in the question.")
    duplicate_action: DuplicateChoice | None = _DUPLICATE_ACTION


class AsIsAnswer(StrictModel):
    """Add the album to the library with its files' own tags (Beets' ``ASIS``),
    or with them as edited, if they were (``RETAG``).
    """

    action: Literal["as_is"]
    album: int
    revision: int = Field(
        description=(
            "The question's revision, so that the files' own tags as an earlier "
            "revision showed them, before a rescan or an edit, are refused."
        )
    )
    duplicate_action: DuplicateChoice | None = _DUPLICATE_ACTION


class SkipAnswer(StrictModel):
    """Leave the album out, and go on with the next (Beets' ``SKIP``)."""

    action: Literal["skip"]
    album: int


class StopAnswer(StrictModel):
    """Stop the whole import. Albums already imported stay. An album being
    saved finishes first. An album in its review is kept.
    """

    action: Literal["stop"]
    album: int


class SearchAnswer(StrictModel):
    """Look the album up again by artist and album, as ``beet``'s "Enter
    search" does. Neither may be blank. The album waits again once it has
    been looked up.
    """

    action: Literal["search"]
    album: int
    search_artist: str
    search_album: str


class ReleaseIdAnswer(StrictModel):
    """Look the album up again as one release, as ``beet``'s "enter Id" does.
    The album waits again once it has been looked up.
    """

    action: Literal["release_id"]
    album: int
    release_id: str = Field(description="A MusicBrainz release ID, or a link to the release.")


class RescanAnswer(StrictModel):
    """Read the album's files from its folders again, and look it up again
    with their tags. The album waits again once it has been looked up.
    """

    action: Literal["rescan"]
    album: int


MAX_YEAR = 9999
"""The largest year an edit may give: four digits, as a date's year has."""
MAX_TRACK_NUMBER = 65535
"""The largest track or disc number an edit may give: the most every format
Beets writes can hold (MP4 keeps each in 16 bits)."""


def _number(maximum: int) -> str:
    return f"A whole number from 1 to {maximum}, or null for none. Left out, it is unchanged."


class AlbumTagEdits(StrictModel):
    """The album's tags to change. Each applies to every track. One left out
    is unchanged.
    """

    albumartist: str | MISSING = Field(
        default=MISSING, description="The album artist. Can't be blank."
    )
    album: str | MISSING = Field(default=MISSING, description="The album's title. Can't be blank.")
    year: int | MISSING | None = Field(default=MISSING, description=_number(MAX_YEAR))


class TrackTagEdits(StrictModel):
    """One track's tags to change. One left out is unchanged."""

    title: str | MISSING = Field(default=MISSING, description="Can't be blank.")
    artist: str | MISSING = Field(
        default=MISSING, description="The track's artist. Can't be blank."
    )
    track: int | MISSING | None = Field(default=MISSING, description=_number(MAX_TRACK_NUMBER))
    disc: int | MISSING | None = Field(default=MISSING, description=_number(MAX_TRACK_NUMBER))


class EditOwnTagsAnswer(StrictModel):
    """Change the files' own tags the album would be added with, before
    adding it. Nothing is written: the album waits again, with a new
    revision whose ``own_tags`` shows the edits. Edits add to earlier ones.
    An ``as_is`` answer then adds the album with them, and writes them into
    the copies in the music area. The inbox is never written.
    """

    action: Literal["edit_own_tags"]
    album: int
    revision: int = Field(
        description="The question's revision, so that edits to tags it no longer shows are refused."
    )
    album_tags: AlbumTagEdits = Field(default_factory=AlbumTagEdits)
    tracks: dict[str, TrackTagEdits] = Field(
        default_factory=dict[str, TrackTagEdits],
        description="Each track's edits, by its file's path as own_tags reports it.",
    )


type TagEdits = dict[str, TagValue | None]
"""Tags to change, by Beets' name."""


class KeepAnswer(StrictModel):
    """Keep the album under review in the library, and go on with the next.

    With edits, they are first written to the library and to the copies in
    the music folder, which are moved if their paths change. If that fails,
    nothing is changed, and the album waits in its review again, with a
    ``save_error``. The inbox is never written.

    An edit gives a tag's new value, or null to clear it, as a blank text or
    an empty list does. A tag left out is unchanged, except that editing
    ``artist`` or ``albumartist`` also sets ``artists`` or ``albumartists``
    to that one name, unless it is edited too, and that ``albumtype``,
    ``mb_artistid`` and ``mb_albumartistid`` are each the first value of
    ``albumtypes``, ``mb_artistids`` and ``mb_albumartistids``. Editing one of
    those replaces the first value and keeps the others, clearing it clears
    them all, and editing the list sets it to the list's first value. The
    review's ``editable`` lists the tags that can be edited.
    """

    action: Literal["keep"]
    album: int
    album_tags: TagEdits = Field(
        default_factory=dict[str, TagValue | None],
        description="Edits to the album's tags. Each applies to every track.",
    )
    tracks: dict[str, TagEdits] = Field(
        default_factory=dict[str, TagEdits],
        description="Each track's edits, by its copy's path as the review reports it.",
    )

    def has_edits(self) -> bool:
        """Whether it changes any tag."""
        return bool(self.album_tags) or any(self.tracks.values())


class RemoveAnswer(StrictModel):
    """Remove the album under review from the library, as ``beet remove -d``
    would: its rows, its copies in the music folder, its art and the folders
    that leaves empty. The inbox is unchanged. Then go on with the next. An
    album it replaced is not brought back.
    """

    action: Literal["remove"]
    album: int


type ReviewAnswer = KeepAnswer | RemoveAnswer
"""An answer about an album under review."""

type LookupAnswer = SearchAnswer | ReleaseIdAnswer | RescanAnswer
"""An answer that looks the album up again rather than deciding about it."""

type Answer = Annotated[
    ApplyAnswer
    | AsIsAnswer
    | EditOwnTagsAnswer
    | SkipAnswer
    | StopAnswer
    | SearchAnswer
    | ReleaseIdAnswer
    | RescanAnswer
    | KeepAnswer
    | RemoveAnswer,
    Field(discriminator="action"),
]


class ImportRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")

    albums: list[str] = Field(
        description=(
            "The albums to import, each named by the first of its folders, as "
            "GET /api/inbox gives it. They are asked about in the inbox's order, "
            "whatever their order here. No other album is imported."
        )
    )
