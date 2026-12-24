"""Albums already in the library that an album being imported would
duplicate, and what became of them. Part of the import's question and
results in ``imports.py``.
"""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from beets_ui.models.base import StrictModel


class AlbumName(StrictModel):
    """An album in the library, by its ID, album artist and title."""

    album_id: int
    album_artist: str
    album: str


class DuplicateOutcome(StrictModel):
    """What became of the albums already in the library that an imported
    album duplicated, by the answer's ``duplicate_action``.

    - ``replace``: they were removed from the library, and their files and
      art in the music area deleted for good.
    - ``keep_both``: they stay, and the album was added beside them.
    """

    action: Literal["replace", "keep_both"]
    albums: list[AlbumName]


class ExistingAlbum(StrictModel):
    """An album already in the library that Beets finds as a duplicate of the
    album being imported, if it is added with an option: one with the same
    album artist and album title as the option gives it.
    """

    album_id: int
    album_artist: str
    album: str
    year: int | None
    track_count: int
    formats: list[str] = Field(description="Its tracks' formats, such as FLAC, each once, sorted.")
    added: AwareDatetime | None = Field(description="When it was added to the library, if known.")


AlbumDuplicates = Annotated[
    list[ExistingAlbum],
    Field(
        description=(
            "Albums already in the library that Beets would find as duplicates if this "
            "option were chosen. If there are any, an answer choosing it needs a "
            "duplicate_action."
        )
    ),
]
"""The albums an option would duplicate."""
