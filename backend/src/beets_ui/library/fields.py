"""Fields read from Beets' objects, validated.

Beets' objects are not typed. Each model here reads the fields one use
needs (``from_attributes``) and validates them strictly, so no unchecked
value leaves the adapter. See engineering/beets.md.
"""

from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field


class _Fields(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)


class ItemId(_Fields):
    id: int


class TrackFields(ItemId):
    """The fields of a Beets ``Item`` that make up a track, as Beets returns them.

    Beets' loader has already normalised the stored values: NULL, a blob or
    text in a number column come back as a default or a string (see the
    trust rules in engineering/beets.md). Validation catches values outside
    the model, and any change in the types Beets returns.
    """

    title: str
    artist: str
    album: str
    length: Annotated[float, Field(ge=0, allow_inf_nan=False)]


class ItemPath(_Fields):
    """A Beets ``Item``'s path, as Beets stores it."""

    path: bytes


class ItemAlbum(_Fields):
    """The album a Beets ``Item`` belongs to, if any."""

    album_id: int | None


class AlbumId(_Fields):
    id: int


class AlbumNames(AlbumId):
    """A Beets ``Album``'s id, album artist and title."""

    albumartist: str
    album: str


class AlbumSummary(AlbumNames):
    """What a question shows of an album already in the library: its year (0
    when there is none) and when it was added, in seconds since the epoch.
    """

    year: int
    added: float


class AlbumRelease(_Fields):
    """The release a Beets ``Album`` was matched to: an empty string if none."""

    mb_albumid: str


class AlbumArt(AlbumId):
    """A Beets ``Album``'s id and art file, as Beets stores it."""

    artpath: bytes | None


class AlbumInfo(_Fields):
    """The fields of a Beets ``AlbumInfo`` that a candidate shows."""

    artist: str | None
    album: str | None
    year: int | None
    tracks: list[object]
    data_source: str | None
    label: str | None
    country: str | None
    media: str | None
    catalognum: str | None


class AlbumTagValues(_Fields):
    """The tags of a Beets ``Album`` that a question compares, as Beets
    stores them: an empty string, or 0, when there is none.
    """

    albumartist: str
    album: str
    year: int
    label: str
    country: str
    albumdisambig: str
    catalognum: str


class ItemMedia(_Fields):
    """A Beets ``Item``'s media, such as ``CD``: a track's tag, not an album's."""

    media: str


class TrackPlace(_Fields):
    """Where a track is and what it is called: from a Beets ``Item``, or from
    the values Beets would store for a release's track. A value Beets would
    not store is missing.
    """

    disc: int | None = None
    track: int | None = None
    title: str | None = None
    artist: str | None = None
    length: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None


class EditableTags(_Fields):
    """The tags of a Beets ``Item`` that editing the files' own tags can
    change. The compilation flag is not among them: it follows the album
    artist.
    """

    albumartist: str
    album: str
    year: int
    title: str
    artist: str
    track: int
    disc: int


class AlbumArtists(_Fields):
    """A Beets ``Item``'s multi-valued album artists: empty for none."""

    albumartists: list[str]


class Distance(_Fields):
    """A Beets ``Distance``: from 0, a perfect match, to 1."""

    distance: float = Field(ge=0, le=1)


class WaveInfo(_Fields):
    """A WAV file's format, as mutagen reads it."""

    audio_format: int


class ItemFormat(_Fields):
    """A Beets ``Item``'s file's format, such as ``FLAC``."""

    format: str


class ListedItem(ItemFormat):
    """What listing the inbox reads of a Beets ``Item`` besides its format:
    its disc number (0 when its tags give none), and its album's title (an
    empty string when they give none).
    """

    disc: int
    album: str
