"""Fields read from Beets' objects, validated.

Beets' objects are not typed. Each model here reads the fields one use
needs (``from_attributes``) and validates them strictly, so no unchecked
value leaves the adapter. See engineering/beets.md.
"""

from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field


class _Fields(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)


class ItemPath(_Fields):
    """A Beets ``Item``'s path, as Beets stores it."""

    path: bytes


class AlbumId(_Fields):
    id: int


class AlbumNames(AlbumId):
    """A Beets ``Album``'s id, album artist and title."""

    albumartist: str
    album: str


class AlbumInfo(_Fields):
    """The fields of a Beets ``AlbumInfo`` that a candidate shows."""

    artist: str | None
    album: str | None
    year: int | None
    tracks: list[object]
    data_source: str | None


class Distance(_Fields):
    """A Beets ``Distance``: from 0, a perfect match, to 1."""

    distance: float = Field(ge=0, le=1)


class WaveInfo(_Fields):
    """A WAV file's format, as mutagen reads it."""

    audio_format: int
