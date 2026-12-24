"""What a client sends to ``/api/import`` (``api/imports.py``): the folder to
import, and the answers to an album's question.
"""

from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from beets_ui.models.base import StrictModel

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
    """Add the album to the library with its files' own tags (Beets' ``ASIS``)."""

    action: Literal["as_is"]
    album: int
    revision: int = Field(
        description=(
            "The question's revision, so that the files' own tags as an earlier "
            "revision showed them, before a rescan, are refused."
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


class KeepAnswer(StrictModel):
    """Keep the album under review in the library, and go on with the next."""

    action: Literal["keep"]
    album: int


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

    folder: str = Field(
        description=(
            "The folder to import, relative to the inbox. Every album Beets finds "
            "in it, and in the folders below it, is imported."
        )
    )
