"""The tags a review can edit: every tag Beets writes to a file, except the
release's ID, which says which release the album is, and lyrics.

Each tag's kind comes from Beets' own type for it. See
engineering/import-review.md#editing.
"""

from typing import Literal

from beets.dbcore import types
from beets.library import Album, Item
from beets.library.fields import TYPE_BY_FIELD

from beets_ui.models.import_requests import MAX_TRACK_NUMBER, MAX_YEAR
from beets_ui.models.review import EditableTag

_NOT_EDITABLE = frozenset({"mb_albumid", "lyrics"})

_REQUIRED = frozenset({"albumartist", "album", "title", "artist"})

_YEAR = (1, MAX_YEAR)
_MONTH = (1, 12)
_DAY = (1, 31)
_COUNT = (1, MAX_TRACK_NUMBER)
# In dB. R128 gains are stored in 16 bits, 8 of them after the point.
_GAIN = (-128, 127)
# A sample's size, where 1 is full scale.
_PEAK = (0, 100)

_RANGES: dict[str, tuple[int, int]] = {
    "year": _YEAR,
    "month": _MONTH,
    "day": _DAY,
    "original_year": _YEAR,
    "original_month": _MONTH,
    "original_day": _DAY,
    "track": _COUNT,
    "tracktotal": _COUNT,
    "disc": _COUNT,
    "disctotal": _COUNT,
    "bpm": _COUNT,
    "r128_album_gain": _GAIN,
    "r128_track_gain": _GAIN,
    "rg_album_gain": _GAIN,
    "rg_track_gain": _GAIN,
    "rg_album_peak": _PEAK,
    "rg_track_peak": _PEAK,
}
"""Each number's smallest and largest value. A number tag a Beets upgrade adds
has none, so the app fails to start, and every test with it, until it does.
"""


def _kind(tag: str) -> Literal["text", "whole_number", "decimal", "yes_no", "list"]:
    match TYPE_BY_FIELD[tag]:
        case types.Boolean():
            return "yes_no"
        case types.BaseInteger():
            return "whole_number"
        case types.BaseFloat():
            return "decimal"
        case types.DelimitedString():
            return "list"
        case _:
            return "text"


def _editable(tag: str) -> EditableTag:
    kind = _kind(tag)
    numeric = kind in {"whole_number", "decimal"}
    minimum, maximum = _RANGES[tag] if numeric else (None, None)
    return EditableTag(
        tag=tag,
        level="album" if tag in Album.item_keys else "track",
        kind=kind,
        required=tag in _REQUIRED,
        minimum=minimum,
        maximum=maximum,
    )


EDITABLE_TAGS = tuple(_editable(tag) for tag in sorted(Item.writable_media_fields - _NOT_EDITABLE))
"""By name."""
