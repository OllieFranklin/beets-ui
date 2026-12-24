"""A release offered for the album an import waits on, in its question
(``imports.py``).
"""

from typing import Literal

from pydantic import Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.duplicates import AlbumDuplicates
lazy from beets_ui.models.match_detail import MatchDetail, Penalty

type CandidateOrigin = Literal["lookup", "search", "release_id"]


class Candidate(StrictModel):
    """A release a metadata source offers for the waiting album.

    ``origin`` is how it was found: by looking the album up with its files'
    tags (``lookup``, also after a rescan), by your search (``search``), or by
    the release ID you gave (``release_id``).
    """

    artist: str | None
    album: str | None
    year: int | None
    track_count: int = Field(description="The release's tracks, whether or not a file matches.")
    match: float = Field(
        ge=0,
        le=100,
        description=(
            "How well the album's files match the release, as a percentage, "
            "rounded to one decimal place, as beet shows it."
        ),
    )
    data_source: str | None = Field(description="The metadata source, such as MusicBrainz.")
    label: str | None
    country: str | None = Field(description="Where it was released, such as GB or XW.")
    media: str | None = Field(description="Such as CD or Digital Media.")
    catalog_number: str | None
    penalties: list[Penalty] = Field(description="Largest first. Empty for a perfect match.")
    detail: MatchDetail
    duplicates: AlbumDuplicates
    origin: CandidateOrigin
