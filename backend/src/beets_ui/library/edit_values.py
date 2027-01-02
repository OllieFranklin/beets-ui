"""A review's edits as they are stored: every tag to set, which can be more
than the tags edited. See engineering/import-review.md#editing.
"""

lazy from beets.library import Album, Item

from beets_ui.library.review import stored_value
lazy from beets_ui.models.import_requests import TagEdits
lazy from beets_ui.models.review import TagValue

type Values = dict[str, TagValue | None]
"""Each tag's new value, or None to clear it."""

_KEPT_TOGETHER = (
    ("albumtype", "albumtypes"),
    ("mb_artistid", "mb_artistids"),
    ("mb_albumartistid", "mb_albumartistids"),
)
"""Tags a file keeps in one place: the first is the first value of the second,
so writing one alone would be undone by the other.
"""


def edit_values(edits: TagEdits) -> Values:
    """``edits`` without the spaces around them, blank ones as None, and with
    an artist's multi-valued tag, which would otherwise still name the old one.
    """
    values = {tag: _trimmed(value) for tag, value in edits.items()}
    for artist, artists in (("artist", "artists"), ("albumartist", "albumartists")):
        name = values.get(artist)
        if isinstance(name, str) and artists not in values:
            values[artists] = [name]
    return values


def with_pairs(values: Values, stored: Album | Item) -> Values:
    """``values`` with both of two tags a file keeps in one place, if either
    is there. ``stored`` is what they will be set on, as it was before.

    A new first value replaces the first one stored, and the others stay.
    Clearing it clears them all, or the next would take its place.
    """
    paired = dict(values)
    for one, many in _KEPT_TOGETHER:
        if one not in values and many not in values:
            continue
        first = values.get(one)
        if many in values:
            others = _texts(values[many])
        else:
            others = [] if first is None else _texts(stored_value(stored, many))[1:]
        if isinstance(first, str):
            others = [first, *(other for other in others if other != first)]
        paired[many] = others or None
        paired[one] = others[0] if others else None
    return paired


def _texts(value: TagValue | None) -> list[str]:
    return value if isinstance(value, list) else []


def _trimmed(value: TagValue | None) -> TagValue | None:
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list):
        return [text.strip() for text in value if text.strip()] or None
    return value
