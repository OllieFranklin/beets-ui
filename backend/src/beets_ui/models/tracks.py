"""``GET /api/tracks``'s body."""

from pydantic import Field

from beets_ui.models.base import StrictModel


class Track(StrictModel):
    """A track in the library."""

    id: int
    title: str | None = Field(description="None when the track has no title.")
    artist: str | None = Field(description="None when the track has no artist.")
    album: str | None = Field(description="None when the track has no album.")
    length: float = Field(ge=0, allow_inf_nan=False, description="Duration in seconds.")
